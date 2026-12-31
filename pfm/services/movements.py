"""Consulta y cambios de los movimientos guardados. Nada se borra: se anula."""
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal

from sqlalchemy import extract, select
from sqlalchemy.orm import Session, selectinload

from ..core.currencies import CURRENCIES
from ..core.enums import ClassificationStatus, Origin, Ownership, PaymentStatus, TransactionType
from ..core.errors import AppError
from ..db.engine import Database
from ..db.models import (Account, Card, Category, ImportFile, ScheduledPayment, Transaction, TransactionShare,
                         TransactionSource)
from ..db.types import utc_now
from ..importing.duplicates import fingerprint
from ..importing.extract import normalized_concept
from ..importing.values import normalize
from .imports import ledger_key, sign_fits
from .links import LinkService


@dataclass
class MovementData:
    """Lo que se puede rellenar. En uno importado, fecha, concepto, importe y cuenta son los del banco y no cambian."""
    day: date
    concept: str
    amount: Decimal  # con signo
    account_id: int
    type: TransactionType
    category_id: int | None = None
    card_id: int | None = None
    ownership: Ownership = Ownership.JOINT
    user_id: int | None = None
    shares: dict[int, Decimal] = field(default_factory=dict)  # {persona: porcentaje}
    accrual: tuple[date, date] | None = None
    notes: str = ""


class MovementService:
    def __init__(self, db: Database, links: LinkService):
        self._db, self._links = db, links

    # --- consultas -----------------------------------------------------------------------
    def years(self) -> list[int]:
        year = extract("year", Transaction.operation_date)
        with self._db.session() as s:
            return list(s.scalars(select(year).distinct().order_by(year.desc())))

    def search(self, year: int | None = None, account_id: int | None = None, text: str = "", *, voided: bool = False,
               type_: TransactionType | None = None) -> list[Transaction]:
        query = select(Transaction).options(selectinload(Transaction.shares))
        query = query.where(Transaction.voided_at.is_not(None) if voided else Transaction.voided_at.is_(None))
        if year:
            query = query.where(extract("year", Transaction.operation_date) == year)
        if account_id:
            query = query.where(Transaction.account_id == account_id)
        if type_:
            query = query.where(Transaction.type == type_)
        if text.strip():
            query = query.where(Transaction.normalized_concept.contains(normalize(text), autoescape=True))
        with self._db.session() as s:
            return list(s.scalars(query.order_by(Transaction.operation_date.desc(), Transaction.id.desc())))

    def sources(self, transaction_id: int) -> list[tuple[str, str]]:
        """Documentos donde aparece: (nombre, hoja y fila)."""
        with self._db.session() as s:
            return [tuple(r) for r in s.execute(
                select(ImportFile.original_name, TransactionSource.source_locator)
                .join(ImportFile, TransactionSource.import_file_id == ImportFile.id)
                .where(TransactionSource.transaction_id == transaction_id).order_by(TransactionSource.id))]

    # --- cambios -------------------------------------------------------------------------
    def save(self, data: MovementData, transaction_id: int | None = None) -> int:
        # Sin volcados a medias: el importe y el tipo cambian juntos y la base exige que casen.
        with self._db.session() as s, s.no_autoflush:
            row = s.get(Transaction, transaction_id, options=[selectinload(Transaction.shares)]) if transaction_id else \
                Transaction(origin=Origin.MANUAL)
            if row is None:
                raise AppError("error.not_found")
            if row.origin == Origin.MANUAL:
                self._set_facts(s, row, data)
            self._set_type(s, row, data.type)
            self._set_category(s, row, data.category_id)
            self._set_owner(row, data)
            if data.accrual and data.accrual[0] > data.accrual[1]:
                raise AppError("error.period_order")
            row.accrual_start, row.accrual_end = data.accrual or (None, None)
            row.notes = data.notes.strip()[:1000] or None
            s.add(row)
            s.flush()
            return row.id

    @staticmethod
    def _set_facts(s: Session, row: Transaction, data: MovementData) -> None:
        account, card = s.get(Account, data.account_id), s.get(Card, data.card_id or 0)
        concept = " ".join(data.concept.split())[:500]
        if account is None:
            raise AppError("error.not_found")
        if not normalized_concept(concept):
            raise AppError("error.concept_required")
        if not data.amount or data.amount != round(data.amount, CURRENCIES[account.currency]):
            raise AppError("error.amount_invalid")
        row.operation_date, row.original_concept, row.normalized_concept = data.day, concept, normalized_concept(concept)
        row.amount, row.currency, row.account_id, row.card_id = data.amount, account.currency, account.id, data.card_id
        row.fingerprint = fingerprint(ledger_key(account.id, card), data.day, data.amount, row.normalized_concept)

    def _set_type(self, s: Session, row: Transaction, type_: TransactionType) -> None:
        if not sign_fits(type_, row.amount):
            raise AppError("error.type_sign")
        if row.type != type_:
            if row.id:
                self._links.release(s, row.id)
            row.type = type_

    @staticmethod
    def _set_category(s: Session, row: Transaction, category_id: int | None) -> None:
        category = s.get(Category, category_id) if category_id else None
        if row.type in (TransactionType.EXPENSE, TransactionType.INCOME, TransactionType.REFUND) and category and \
                (category.kind == "income") != (row.type == TransactionType.INCOME):
            raise AppError("error.category_kind")
        if row.category_id != category_id or row.classification_status is None:
            row.category_id, row.rule_id, row.classification_confidence = category_id, None, None
            row.classification_status = ClassificationStatus.USER if category_id else ClassificationStatus.PENDING

    @staticmethod
    def _set_owner(row: Transaction, data: MovementData) -> None:
        shares = {u: p for u, p in data.shares.items() if p} if data.ownership == Ownership.SHARED else {}
        if data.ownership == Ownership.INDIVIDUAL and not data.user_id:
            raise AppError("error.person_required")
        if data.ownership == Ownership.SHARED and (sum(shares.values()) != 100 or min(shares.values()) < 0):
            raise AppError("error.shares_total")
        row.ownership = data.ownership
        # En lo conjunto se conserva quién usó la tarjeta.
        row.user_id = data.user_id if data.ownership == Ownership.INDIVIDUAL else row.user_id
        current = {x.user_id: x for x in row.shares}
        row.shares = [current.get(u) or TransactionShare(user_id=u) for u in sorted(shares)]
        for share in row.shares:
            share.percent = shares[share.user_id]

    def set_type(self, ids: Iterable[int], type_: TransactionType) -> None:
        with self._db.session() as s:
            for row in s.scalars(select(Transaction).where(Transaction.id.in_(list(ids)))):
                self._set_type(s, row, type_)
                category = s.get(Category, row.category_id or 0)
                if category and type_ in (TransactionType.EXPENSE, TransactionType.INCOME, TransactionType.REFUND) and \
                        (category.kind == "income") != (type_ == TransactionType.INCOME):
                    self._set_category(s, row, None)

    def set_owner(self, ids: Iterable[int], ownership: Ownership, user_id: int | None = None,
                  shares: dict[int, Decimal] | None = None) -> None:
        with self._db.session() as s:
            for row in s.scalars(select(Transaction).where(Transaction.id.in_(list(ids))).options(selectinload(Transaction.shares))):
                self._set_owner(row, MovementData(row.operation_date, "", row.amount, row.account_id, row.type,
                                                  ownership=ownership, user_id=user_id, shares=shares or {}))

    def void(self, ids: Iterable[int]) -> None:
        """Deja de contar, pero se conserva y se puede recuperar."""
        with self._db.session() as s:
            for row in s.scalars(select(Transaction).where(Transaction.id.in_(list(ids)), Transaction.voided_at.is_(None))):
                self._links.release(s, row.id)
                for payment in s.scalars(select(ScheduledPayment).where(ScheduledPayment.transaction_id == row.id)):
                    payment.transaction_id, payment.status = None, PaymentStatus.PENDING
                row.voided_at = utc_now()

    def unvoid(self, ids: Iterable[int]) -> None:
        with self._db.session() as s:
            for row in s.scalars(select(Transaction).where(Transaction.id.in_(list(ids)))):
                row.voided_at = None
