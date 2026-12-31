"""Preparación de los extractos elegidos: lectura, cuenta a la que pertenecen y formato recordado."""
from dataclasses import dataclass, field
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..core.enums import CardType, ImportFileStatus
from ..core.errors import AppError
from ..core.iban import iban_fingerprint
from ..db.engine import Database
from ..db.models import Account, BankProfile, Card, ImportFile
from ..importing import layout as lay
from ..importing.extract import Extraction, extract, suggest_invert
from ..importing.readers import RawFile, read_file


@dataclass
class Draft:
    """Un extracto leído y aún no guardado. Si `needs_setup`, el usuario debe confirmar cuenta y formato."""
    raw: RawFile
    sheet: int
    layout: lay.Layout
    account_id: int | None = None
    card_id: int | None = None
    needs_setup: bool = True
    remembered: bool = False  # el formato viene de una importación anterior
    ambiguous: list[str] = field(default_factory=list)
    iban_hashes: set[str] = field(default_factory=set)


class StatementService:
    def __init__(self, db: Database):
        self._db = db

    def prepare(self, paths: list[Path]) -> tuple[list[Draft], list[tuple[str, AppError]]]:
        """Los que se pueden leer, y los que no con su motivo."""
        drafts, errors, seen = [], [], set()
        for path in paths:
            try:
                raw = read_file(path)
                if raw.sha256 in seen:
                    raise AppError("error.file_repeated")
                seen.add(raw.sha256)
                with self._db.session() as s:
                    previous = s.scalar(select(ImportFile).where(ImportFile.sha256 == raw.sha256,
                                                                 ImportFile.status == ImportFileStatus.IMPORTED))
                    if previous:
                        raise AppError("error.file_imported", name=previous.original_name,
                                       day=previous.imported_at.astimezone().date().isoformat())
                    drafts.append(self._draft(s, raw))
            except AppError as e:
                errors.append((path.name, e))
            except OSError as e:
                errors.append((path.name, AppError("error.file", detail=e.strerror or type(e).__name__)))
        return drafts, errors

    def _draft(self, s: Session, raw: RawFile) -> Draft:
        signatures = set(s.scalars(select(BankProfile.signature).where(BankProfile.active)))
        known = lay.find_header(raw, signatures)
        sheet, layout = (known[0], lay.Layout(known[1])) if known else lay.guess(raw)
        ibans, endings = lay.identifiers(raw.sheets[sheet], layout.header_row)
        draft = Draft(raw, sheet, layout, iban_hashes={iban_fingerprint(i) for i in ibans})
        draft.account_id, draft.card_id = self._owner(s, draft.iban_hashes, endings)
        identified = draft.account_id is not None

        header = known[2] if known else lay.layout_signature(raw.sheets[sheet], layout)
        profiles = select(BankProfile).where(BankProfile.signature == header, BankProfile.active)
        used = select(ImportFile).join(BankProfile, ImportFile.profile_id == BankProfile.id).where(
            BankProfile.signature == header, ImportFile.status == ImportFileStatus.IMPORTED).order_by(ImportFile.id.desc())
        if identified:
            used = used.where(ImportFile.account_id == draft.account_id, ImportFile.card_id.is_(draft.card_id)
                              if draft.card_id is None else ImportFile.card_id == draft.card_id)
        last = s.scalars(used.limit(1)).first()
        profile = s.get(BankProfile, last.profile_id) if last else \
            s.scalars(profiles.order_by(BankProfile.id.desc()).limit(1)).first()
        if last and not identified:
            draft.account_id, draft.card_id = last.account_id, last.card_id  # solo se propone
        if profile:
            draft.layout, draft.remembered = lay.from_json(profile.mapping, layout.header_row), True
        elif layout.complete:
            _, draft.ambiguous = lay.guess_formats(raw.sheets[sheet], layout)
        # Sin preguntar solo si el documento dice de qué cuenta es y ya se importó otro igual de esa cuenta.
        draft.needs_setup = not (identified and last and self.preview(draft, s).rows)
        return draft

    @staticmethod
    def _owner(s: Session, iban_hashes: set[str], endings: set[str]) -> tuple[int | None, int | None]:
        accounts = s.scalars(select(Account).where(Account.iban_hash.in_(iban_hashes))).all()
        cards = s.scalars(select(Card).where(Card.last4.in_(endings))).all()
        if len(accounts) == 1:
            cards = [c for c in cards if c.account_id == accounts[0].id]
        if len(cards) == 1 and len(endings) == 1:
            return cards[0].account_id, cards[0].id
        return (accounts[0].id, None) if len(accounts) == 1 and not endings else (None, None)

    def preview(self, draft: Draft, session: Session | None = None) -> Extraction:
        """Lo que se importaría con la disposición actual del borrador."""
        currency = "EUR"
        if draft.account_id:
            if session:
                currency = session.get(Account, draft.account_id).currency
            else:
                with self._db.session() as s:
                    currency = s.get(Account, draft.account_id).currency
        return extract(draft.raw, draft.sheet, draft.layout, currency)

    def suggests_invert(self, draft: Draft) -> bool:
        if not draft.card_id or not draft.layout.complete:
            return False
        with self._db.session() as s:
            credit = s.get(Card, draft.card_id).type == CardType.CREDIT
        return suggest_invert(self.preview(draft), credit)

    def other_iban(self, draft: Draft) -> bool:
        """El documento lleva el IBAN de una cuenta que no es la elegida."""
        if not draft.iban_hashes or not draft.account_id:
            return False
        with self._db.session() as s:
            own = s.get(Account, draft.account_id).iban_hash
        return own is not None and own not in draft.iban_hashes

    @staticmethod
    def save_profile(s: Session, draft: Draft) -> int:
        """Recuerda el formato. Si cambia, guarda una versión nueva y conserva la anterior."""
        header = lay.layout_signature(draft.raw.sheets[draft.sheet], draft.layout)
        mapping = draft.layout.to_json()
        same = s.scalars(select(BankProfile).where(BankProfile.signature == header)
                         .order_by(BankProfile.version.desc())).all()
        for profile in same:
            if profile.mapping == mapping:
                return profile.id
        account = s.get(Account, draft.account_id)
        profile = BankProfile(name=f"formato {header[:12]}", version=same[0].version + 1 if same else 1,
                              bank_id=account.bank_id, format=draft.raw.format, signature=header, mapping=mapping)
        s.add(profile)
        s.flush()
        return profile.id
