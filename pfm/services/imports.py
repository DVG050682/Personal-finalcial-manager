"""Una importación de principio a fin: filas por revisar, decisiones del usuario y confirmación."""
import logging
from collections import Counter
from collections.abc import Callable, Iterable
from datetime import date, timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy import delete, or_, select
from sqlalchemy.orm import Session, selectinload

from ..core.currencies import CURRENCIES
from ..core.enums import (BatchStatus, CardType, DuplicateStatus, ImportFileStatus, ImportMode,
                          Origin, Ownership, StagedDecision, TransactionType)
from ..core.errors import AppError
from ..db.engine import Database
from ..db.models import (Account, Card, ImportBatch, ImportFile, StagedTransaction, Transaction,
                         TransactionSource)
from ..db.types import utc_now
from ..finance.links import guess_type
from ..importing.duplicates import WINDOW, Entry, Statement, find_duplicates, fingerprint
from ..importing.extract import Extraction, normalized_concept
from .backups import IMPORT, BackupService
from .classification import ClassificationService
from .statements import Draft, StatementService

log = logging.getLogger(__name__)

BLOCKING = {"date", "amount", "concept", "currency"}  # sin esto no se puede importar; el resto son avisos
_AUTOMATIC = {DuplicateStatus.NEW: StagedDecision.IMPORT, DuplicateStatus.CONFIRMED: StagedDecision.SKIP}


def _is_credit(card: Card | None) -> bool:
    return card is not None and card.type == CardType.CREDIT


def ledger_key(account_id: int, card: Card | None) -> str:
    """Lo que se compara entre sí. Una tarjeta de crédito tiene sus propios movimientos; una de débito, los de la cuenta."""
    return f"card:{card.id}" if _is_credit(card) else f"account:{account_id}"


def sign_fits(type_: TransactionType, amount: Decimal) -> bool:
    if type_ == TransactionType.EXPENSE:
        return amount <= 0
    return amount >= 0 or type_ not in (TransactionType.INCOME, TransactionType.REFUND)


class ImportService:
    def __init__(self, db: Database, backups: BackupService, statements: StatementService,
                 classification: ClassificationService, after: Callable[[], object]):
        self._db, self._backups, self._statements = db, backups, statements
        self._classification, self._after = classification, after  # `after`: qué hacer con los movimientos nuevos

    # --- consultas -----------------------------------------------------------------------
    def open_batch(self) -> ImportBatch | None:
        """La importación sin terminar, también si el programa se cerró a medias."""
        with self._db.session() as s:
            return s.scalar(select(ImportBatch).options(selectinload(ImportBatch.files))
                            .where(ImportBatch.status == BatchStatus.REVIEW))

    def history(self) -> list[ImportBatch]:
        with self._db.session() as s:
            return list(s.scalars(select(ImportBatch).options(selectinload(ImportBatch.files))
                                  .where(ImportBatch.status != BatchStatus.REVIEW).order_by(ImportBatch.id.desc())))

    def rows(self, batch_id: int) -> list[StagedTransaction]:
        with self._db.session() as s:
            return self._rows(s, batch_id)

    def counterpart(self, row: StagedTransaction) -> Transaction | StagedTransaction | None:
        """El movimiento o la fila con la que coincide."""
        with self._db.session() as s:
            if row.duplicate_of_id:
                return s.get(Transaction, row.duplicate_of_id)
            return s.get(StagedTransaction, row.duplicate_of_staged_id) if row.duplicate_of_staged_id else None

    def summary(self, batch_id: int) -> dict[str, int]:
        with self._db.session() as s:
            return self._summary(s, batch_id)

    @staticmethod
    def _rows(s: Session, batch_id: int) -> list[StagedTransaction]:
        return list(s.scalars(select(StagedTransaction).join(ImportFile, StagedTransaction.import_file_id == ImportFile.id)
                              .where(ImportFile.batch_id == batch_id)
                              .order_by(StagedTransaction.import_file_id, StagedTransaction.row_number)))

    def _summary(self, s: Session, batch_id: int) -> dict[str, int]:
        rows = self._rows(s, batch_id)
        files = s.scalars(select(ImportFile).where(ImportFile.batch_id == batch_id)).all()
        included = [r for r in rows if r.decision == StagedDecision.IMPORT]
        types = Counter(r.type for r in included)
        duplicates = Counter(r.duplicate_status for r in rows)
        warnings = [f.warnings or {} for f in files]
        return {
            "files": sum(f.status != ImportFileStatus.ERROR for f in files),
            "unreadable": sum(f.status == ImportFileStatus.ERROR for f in files),
            "found": len(rows), "to_import": len(included),
            "duplicates": duplicates[DuplicateStatus.CONFIRMED],
            "possible": duplicates[DuplicateStatus.POSSIBLE] + duplicates[DuplicateStatus.UPDATE],
            "pending": sum(r.decision == StagedDecision.PENDING for r in rows),
            "problems": sum(bool(BLOCKING & set(r.problems or ())) for r in rows),
            "expenses": types[TransactionType.EXPENSE], "incomes": types[TransactionType.INCOME],
            "others": len(included) - types[TransactionType.EXPENSE] - types[TransactionType.INCOME],
            "unclassified": sum(r.category_id is None for r in included),
            "ignored": sum(w.get("ignored_count", 0) for w in warnings),
            "balance_breaks": sum(len(w.get("balance_breaks") or ()) for w in warnings),
        }

    # --- inicio --------------------------------------------------------------------------
    def start(self, drafts: list[Draft], errors: Iterable[tuple[str, AppError]] = ()) -> int:
        """Guarda las filas para revisarlas. Todo o nada; aún no se crea ningún movimiento."""
        extractions = [self._statements.preview(d) for d in drafts]
        for draft, extraction in zip(drafts, extractions):
            if not draft.account_id or not draft.layout.complete:
                raise AppError("error.setup_incomplete")
            if not extraction.rows:
                raise AppError("error.no_rows", name=draft.raw.path.name)
        if not drafts:
            raise AppError("error.no_files")
        with self._db.session() as s:
            if s.scalar(select(ImportBatch.id).where(ImportBatch.status == BatchStatus.REVIEW)):
                raise AppError("error.import_open")
            first = s.scalar(select(ImportBatch.id).where(ImportBatch.status == BatchStatus.CONFIRMED).limit(1)) is None
            batch = ImportBatch(mode=ImportMode.HISTORICAL if first else ImportMode.MONTHLY, status=BatchStatus.REVIEW,
                                summary={"errors": [[name, e.key, e.params] for name, e in errors]})
            s.add(batch)
            s.flush()
            for draft, extraction in zip(drafts, extractions):
                self._stage(s, batch, draft, extraction)
            s.flush()
            self._analyze(s, batch.id)
            batch_id = batch.id
        self._classification.classify_pending()
        return batch_id

    def _stage(self, s: Session, batch: ImportBatch, draft: Draft, extraction: Extraction) -> None:
        account = s.get(Account, draft.account_id)
        card = s.get(Card, draft.card_id) if draft.card_id else None
        breaks = extraction.balance_breaks
        locators = {r.number: r.locator for r in extraction.rows}
        start, end = extraction.period or (None, None)
        file = ImportFile(
            batch_id=batch.id, original_name=draft.raw.path.name[-255:], source_path=str(draft.raw.path)[-1024:],
            format=draft.raw.format, sha256=draft.raw.sha256, bank_id=account.bank_id, account_id=account.id,
            card_id=draft.card_id, profile_id=self._statements.save_profile(s, draft), status=ImportFileStatus.READ,
            period_start=start, period_end=end, opening_balance=extraction.opening_balance,
            closing_balance=extraction.closing_balance, rows_found=len(extraction.rows),
            warnings={"ignored_count": len(extraction.ignored), "ignored": extraction.ignored[:20],
                      "other_sheets": extraction.other_sheets,
                      "balance_breaks": None if breaks is None else [locators[n] for n in breaks]})
        s.add(file)
        s.flush()
        for row in extraction.rows:
            concept = normalized_concept(row.concept)
            complete = row.date and row.amount is not None and concept
            s.add(StagedTransaction(
                import_file_id=file.id, row_number=row.number, source_locator=row.locator, raw={"cells": row.raw},
                operation_date=row.date, booking_date=row.booking_date, concept=row.concept or None,
                normalized_concept=concept or None, amount=row.amount, currency=row.currency, balance_after=row.balance,
                bank_reference=row.reference, account_id=account.id, card_id=draft.card_id,
                type=None if row.amount is None else guess_type(concept, row.amount, _is_credit(card)), problems=row.problems,
                fingerprint=fingerprint(ledger_key(account.id, card), row.date, row.amount, concept) if complete else None))

    # --- duplicados ----------------------------------------------------------------------
    def _analyze(self, s: Session, batch_id: int) -> None:
        """Vuelve a comparar todas las filas. Respeta lo que ya haya decidido el usuario."""
        s.flush()
        rows = self._rows(s, batch_id)
        cards = {c.id: c for c in s.scalars(select(Card))}
        documents = {f.id: f for f in s.scalars(select(ImportFile).where(ImportFile.batch_id == batch_id))}
        periods = {f.id: (f.period_start, f.period_end) for f in documents.values() if f.period_start}
        files: dict[int, list[Entry]] = {}
        for r in rows:
            if r.fingerprint and r.operation_date and r.amount is not None:
                files.setdefault(r.import_file_id, []).append(Entry(
                    ("row", r.id), ledger_key(r.account_id, cards.get(r.card_id)), r.operation_date, r.amount,
                    r.normalized_concept or "", r.fingerprint, r.balance_after, r.bank_reference,
                    periods=[periods[r.import_file_id]] if r.import_file_id in periods else []))
        previous = s.scalars(select(ImportFile).where(ImportFile.status == ImportFileStatus.IMPORTED,
                                                      ImportFile.period_start.is_not(None)))
        matches = find_duplicates(list(files.values()), self._stored(s, batch_id, rows, cards),
                                  [self._statement(documents[f], cards) for f in files],
                                  [d for f in previous if (d := self._statement(f, cards))])
        for r in rows:
            match = matches.get(("row", r.id))
            kind, other = match.of if match and match.of else (None, None)
            r.duplicate_status = match.status if match else None
            r.duplicate_confidence = match.confidence if match else None
            r.duplicate_of_id = other if kind == "transaction" else None
            r.duplicate_of_staged_id = other if kind == "row" else None
            if r.decision == StagedDecision.UPDATE_EXISTING and not r.duplicate_of_id:
                r.decided_by_user = False
            if not r.decided_by_user:
                r.decision = _AUTOMATIC.get(r.duplicate_status, StagedDecision.PENDING)
                if r.decision == StagedDecision.IMPORT and BLOCKING & set(r.problems or ()):
                    r.decision = StagedDecision.PENDING

    @staticmethod
    def _statement(file: ImportFile, cards: dict[int, Card]) -> Statement | None:
        """Con saltos de saldo no sirve: podría faltar justo lo que se repite."""
        sound = file.period_start and not (file.warnings or {}).get("balance_breaks")
        return Statement(ledger_key(file.account_id, cards.get(file.card_id)), file.period_start, file.period_end,
                         file.opening_balance, file.closing_balance) if sound else None

    @staticmethod
    def _stored(s: Session, batch_id: int, rows: list[StagedTransaction], cards: dict[int, Card]) -> list[Entry]:
        """Solo los movimientos de esas cuentas y fechas: el histórico no se vuelve a procesar."""
        days = [r.operation_date for r in rows if r.operation_date]
        if not days:
            return []
        margin = WINDOW + timedelta(days=1)
        prints = select(StagedTransaction.fingerprint).join(
            ImportFile, StagedTransaction.import_file_id == ImportFile.id).where(ImportFile.batch_id == batch_id)
        # También los anulados: volver a importar el extracto no debe resucitarlos.
        found = s.scalars(select(Transaction).where(
            Transaction.account_id.in_({r.account_id for r in rows}),
            or_(Transaction.operation_date.between(min(days) - margin, max(days) + margin),
                Transaction.fingerprint.in_(prints))).order_by(Transaction.id)).all()
        periods: dict[int, list[tuple[date, date]]] = {}
        sources = select(TransactionSource.transaction_id, ImportFile.period_start, ImportFile.period_end).join(
            ImportFile, TransactionSource.import_file_id == ImportFile.id).join(
            Transaction, TransactionSource.transaction_id == Transaction.id).where(
            Transaction.account_id.in_({r.account_id for r in rows}), ImportFile.period_start.is_not(None))
        for tx, start, end in s.execute(sources):
            periods.setdefault(tx, []).append((start, end))
        return [Entry(("transaction", t.id), ledger_key(t.account_id, cards.get(t.card_id)), t.operation_date, t.amount,
                      t.normalized_concept, t.fingerprint, t.balance_after, t.bank_reference, t.origin == Origin.MANUAL,
                      periods.get(t.id, [])) for t in found]

    # --- revisión ------------------------------------------------------------------------
    def _editable(self, s: Session, ids: Iterable[int]) -> tuple[int, list[StagedTransaction]]:
        rows = list(s.scalars(select(StagedTransaction).where(StagedTransaction.id.in_(list(ids)))))
        batches = {s.get(ImportFile, r.import_file_id).batch_id for r in rows}
        if len(batches) != 1 or s.get(ImportBatch, *batches).status != BatchStatus.REVIEW:
            raise AppError("error.not_found")
        return batches.pop(), rows

    def edit(self, row_id: int, field: str, value: Any) -> None:
        """Corrige `operation_date`, `concept`, `amount` o `currency` de una fila."""
        with self._db.session() as s:
            batch_id, (row,) = self._editable(s, [row_id])
            if field == "concept":
                value = " ".join(value.split())[:500]
                row.normalized_concept = normalized_concept(value) or None
            elif field == "amount" and value != round(value, CURRENCIES[s.get(Account, row.account_id).currency]):
                raise AppError("error.amount_invalid")
            elif field == "currency" and value not in CURRENCIES:
                raise AppError("error.currency_unknown")
            elif field not in ("operation_date", "amount", "currency"):
                raise ValueError(field)
            setattr(row, field, value or (value if field == "amount" else None))
            if field == "amount" and (row.type is None or not sign_fits(row.type, value)):
                row.type = guess_type(row.normalized_concept or "", value, _is_credit(s.get(Card, row.card_id or 0)))
            self._recheck(s, row)
            row.decided_by_user = False
            self._analyze(s, batch_id)

    @staticmethod
    def _recheck(s: Session, row: StagedTransaction) -> None:
        missing = {"date": row.operation_date is None, "amount": row.amount is None, "concept": not row.concept,
                   "currency": row.currency != s.get(Account, row.account_id).currency}
        row.problems = [p for p in row.problems or () if p not in missing] + [p for p, bad in missing.items() if bad]
        if row.fingerprint is None and not BLOCKING - {"currency"} & set(row.problems):
            card = s.get(Card, row.card_id) if row.card_id else None
            row.fingerprint = fingerprint(ledger_key(row.account_id, card), row.operation_date, row.amount,
                                          row.normalized_concept)

    def set_account(self, ids: Iterable[int], account_id: int, card_id: int | None = None) -> None:
        with self._db.session() as s:
            batch_id, rows = self._editable(s, ids)
            for row in rows:
                row.account_id, row.card_id, row.fingerprint = account_id, card_id, None
                row.decided_by_user = False
                self._recheck(s, row)
            self._analyze(s, batch_id)

    def set_type(self, ids: Iterable[int], type_: TransactionType) -> None:
        with self._db.session() as s:
            for row in self._editable(s, ids)[1]:
                if row.amount is not None and not sign_fits(type_, row.amount):
                    raise AppError("error.type_sign")
                row.type = type_

    def set_category(self, ids: Iterable[int], category_id: int | None) -> None:
        ids = list(ids)
        with self._db.session() as s:
            self._editable(s, ids)
        self._classification.assign(StagedTransaction, ids, category_id)

    def decide(self, ids: Iterable[int], decision: StagedDecision) -> None:
        with self._db.session() as s:
            for row in self._editable(s, ids)[1]:
                if decision != StagedDecision.SKIP and BLOCKING & set(row.problems or ()):
                    raise AppError("error.row_incomplete")
                if decision == StagedDecision.UPDATE_EXISTING and not row.duplicate_of_id:
                    raise AppError("error.nothing_to_update")
                row.decision, row.decided_by_user = decision, True

    # --- final ---------------------------------------------------------------------------
    def cancel(self, batch_id: int) -> None:
        with self._db.session() as s:
            batch = self._batch(s, batch_id)
            batch.status, batch.finished_at = BatchStatus.CANCELLED, utc_now()
            for file in batch.files:
                file.status = ImportFileStatus.CANCELLED
                s.execute(delete(StagedTransaction).where(StagedTransaction.import_file_id == file.id))

    @staticmethod
    def _batch(s: Session, batch_id: int) -> ImportBatch:
        batch = s.get(ImportBatch, batch_id)
        if batch is None or batch.status != BatchStatus.REVIEW:
            raise AppError("error.not_found")
        return batch

    def confirm(self, batch_id: int) -> dict[str, int]:
        """Crea los movimientos en una sola transacción, con una copia de seguridad previa."""
        with self._db.session() as s:
            self._batch(s, batch_id)
            if any(r.decision == StagedDecision.PENDING for r in self._rows(s, batch_id)):
                raise AppError("error.import_pending")
        self._backups.create(IMPORT)
        with self._db.session() as s:
            batch = self._batch(s, batch_id)
            summary = self._summary(s, batch_id)
            rows = self._rows(s, batch_id)
            targets = self._create(s, [r for r in rows if r.decision == StagedDecision.IMPORT])
            for r in rows:
                if r.decision == StagedDecision.UPDATE_EXISTING:
                    self._update(s.get(Transaction, r.duplicate_of_id), r)
                if r.decision != StagedDecision.IMPORT:
                    # Siempre apunta a un movimiento guardado o a una fila anterior, ya resuelta.
                    targets[r.id] = r.duplicate_of_id or targets.get(r.duplicate_of_staged_id)
                r.transaction_id = targets[r.id]
                if r.transaction_id:
                    s.add(TransactionSource(transaction_id=r.transaction_id, import_file_id=r.import_file_id,
                                            row_number=r.row_number, source_locator=r.source_locator,
                                            raw_text=" | ".join(r.raw["cells"])[:2000]))
            imported = Counter(r.import_file_id for r in rows if r.decision == StagedDecision.IMPORT)
            for file in batch.files:
                file.status, file.rows_imported, file.imported_at = ImportFileStatus.IMPORTED, imported[file.id], utc_now()
            batch.status, batch.finished_at = BatchStatus.CONFIRMED, utc_now()
            batch.summary = (batch.summary or {}) | summary
        self._after()
        log.info("Importación %s confirmada: %s movimientos", batch_id, summary["to_import"])
        return summary

    @staticmethod
    def _create(s: Session, rows: list[StagedTransaction]) -> dict[int, int | None]:
        accounts = {a.id: a for a in s.scalars(select(Account).options(selectinload(Account.holders)))}
        cards = {c.id: c for c in s.scalars(select(Card))}
        created = {}
        for r in rows:
            account, card = accounts[r.account_id], cards.get(r.card_id)
            if BLOCKING & set(r.problems or ()) or r.currency != account.currency:
                raise AppError("error.row_incomplete")
            joint = len(account.holders) > 1
            created[r.id] = Transaction(
                operation_date=r.operation_date, booking_date=r.booking_date, original_concept=r.concept,
                normalized_concept=r.normalized_concept, amount=r.amount, currency=r.currency,
                balance_after=r.balance_after, account_id=r.account_id, card_id=r.card_id, type=r.type,
                ownership=Ownership.JOINT if joint else Ownership.INDIVIDUAL,
                user_id=card.holder_id if card else None if joint else account.holders[0].id,
                category_id=r.category_id, merchant_id=r.merchant_id, classification_status=r.classification_status,
                origin=Origin.IMPORTED, bank_reference=r.bank_reference, fingerprint=r.fingerprint)
        s.add_all(created.values())
        s.flush()
        return {row_id: t.id for row_id, t in created.items()}

    @staticmethod
    def _update(transaction: Transaction, row: StagedTransaction) -> None:
        """Lo que puede cambiar el banco. La categoría y las notas son del usuario."""
        transaction.operation_date, transaction.booking_date = row.operation_date, row.booking_date
        transaction.original_concept, transaction.normalized_concept = row.concept, row.normalized_concept
        transaction.balance_after = row.balance_after
        transaction.bank_reference = row.bank_reference or transaction.bank_reference
        transaction.fingerprint = row.fingerprint
