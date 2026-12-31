"""Personas, bancos, cuentas y tarjetas. Nada se borra: se desactiva."""
import re
from collections.abc import Iterable

from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload, selectinload

from ..core.currencies import CURRENCIES
from ..core.enums import AccountType, CardType
from ..core.errors import AppError
from ..core.iban import iban_fingerprint, normalize_iban
from ..db.engine import Database
from ..db.models import Account, Bank, Card, Transaction, User


def _clean_name(s: Session, model, name: str, own_id: int | None) -> str:
    name = " ".join(name.split())
    if not name:
        raise AppError("error.name_required")
    if len(name) > 80:
        raise AppError("error.name_long")
    # En Python, porque SQLite no iguala «Á» y «á».
    if any(n.casefold() == name.casefold() for i, n in s.execute(select(model.id, model.name)) if i != own_id):
        raise AppError("error.name_taken", name=name)
    return name


def _row(s: Session, model, row_id: int):
    row = s.get(model, row_id)
    if row is None:
        raise AppError("error.not_found")
    return row


def _bank(s: Session, name: str) -> Bank | None:
    """El banco con ese nombre; si no existe, se crea."""
    name = " ".join(name.split())
    if not name:
        return None
    for bank in s.scalars(select(Bank)):
        if bank.name.casefold() == name.casefold():
            return bank
    bank = Bank(name=_clean_name(s, Bank, name, None))
    s.add(bank)
    return bank


class PeopleService:
    def __init__(self, db: Database):
        self._db = db

    # --- consultas -----------------------------------------------------------------------
    def users(self, only_active: bool = False) -> list[User]:
        query = select(User).order_by(User.id)
        with self._db.session() as s:
            return list(s.scalars(query.where(User.active) if only_active else query))

    def banks(self) -> list[Bank]:
        with self._db.session() as s:
            return sorted(s.scalars(select(Bank)), key=lambda b: b.name.casefold())

    def accounts(self, only_active: bool = False) -> list[Account]:
        query = select(Account).options(joinedload(Account.bank), selectinload(Account.holders)).order_by(Account.id)
        with self._db.session() as s:
            return list(s.scalars(query.where(Account.active) if only_active else query))

    def cards(self) -> list[Card]:
        with self._db.session() as s:
            return list(s.scalars(select(Card).order_by(Card.id).options(
                joinedload(Card.bank), joinedload(Card.account), joinedload(Card.holder))))

    def transaction_count(self) -> int:
        with self._db.session() as s:
            return s.scalar(select(func.count()).select_from(Transaction).where(Transaction.voided_at.is_(None)))

    # --- cambios -------------------------------------------------------------------------
    def save_user(self, name: str, user_id: int | None = None) -> int:
        with self._db.session() as s:
            user = _row(s, User, user_id) if user_id else User()
            user.name = _clean_name(s, User, name, user_id)
            s.add(user)
            s.flush()
            return user.id

    def save_account(self, *, name: str, type: AccountType, currency: str, holder_ids: Iterable[int], bank: str = "",
                     iban: str = "", account_id: int | None = None) -> int:
        """`iban` vacío deja el que hubiera."""
        with self._db.session() as s, s.no_autoflush:
            account = _row(s, Account, account_id) if account_id else Account()
            if currency not in CURRENCIES:
                raise AppError("error.currency_unknown")
            if account_id and currency != account.currency and s.scalar(
                    select(Transaction.id).where(Transaction.account_id == account_id).limit(1)):
                raise AppError("error.currency_in_use")
            holders = list(s.scalars(select(User).where(User.id.in_(set(holder_ids))).order_by(User.id)))
            if not holders:
                raise AppError("error.holder_required")
            if type != AccountType.CASH and not bank.strip():
                raise AppError("error.bank_required")
            account.name = _clean_name(s, Account, name, account_id)
            account.type, account.currency, account.holders = type, currency, holders
            account.bank = _bank(s, bank)
            if iban.strip():
                iban = normalize_iban(iban)
                fingerprint = iban_fingerprint(iban)
                owner = s.scalar(select(Account).where(Account.iban_hash == fingerprint))
                if owner and owner.id != account_id:
                    raise AppError("error.iban_taken", name=owner.name)
                account.iban_hash, account.iban_last4 = fingerprint, iban[-4:]
            s.add(account)
            s.flush()
            return account.id

    def save_card(self, *, name: str, type: CardType, account_id: int, holder_id: int, bank: str = "",
                  last4: str = "", card_id: int | None = None) -> int:
        """Sin banco, el de la cuenta."""
        last4 = last4.strip()
        if last4 and not re.fullmatch(r"[0-9]{4}", last4):
            raise AppError("error.last4_invalid")
        with self._db.session() as s, s.no_autoflush:
            card = _row(s, Card, card_id) if card_id else Card()
            account, holder = _row(s, Account, account_id), _row(s, User, holder_id)
            card.name = _clean_name(s, Card, name, card_id)
            card.type, card.account, card.holder, card.last4 = type, account, holder, last4 or None
            card.bank = _bank(s, bank) or account.bank
            s.add(card)
            s.flush()
            return card.id

    def set_active(self, model: type[User] | type[Account] | type[Card], row_id: int, active: bool) -> None:
        with self._db.session() as s:
            _row(s, model, row_id).active = active
