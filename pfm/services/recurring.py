"""Gastos recurrentes y sus pagos previstos. Un pago previsto no es un gasto hasta que existe su movimiento."""
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..classification.concepts import concept_key
from ..core.currencies import CURRENCIES
from ..core.enums import ClassificationStatus, FrequencyUnit, Ownership, PaymentStatus, TransactionType
from ..core.errors import AppError
from ..db.engine import Database
from ..db.models import RecurringExpense, ScheduledPayment, Transaction
from ..finance.periods import add_months, occurrences
from ..finance.recurring import Due, Payment, Suggestion, candidates, match, suggest

HORIZON = 13  # meses de calendario que se preparan


@dataclass
class RecurringData:
    concept: str
    amount: Decimal
    currency: str
    unit: FrequencyUnit
    first: date
    interval: int = 1
    end: date | None = None
    estimate: bool = False
    prorate: bool = False
    category_id: int | None = None
    merchant_id: int | None = None
    account_id: int | None = None
    ownership: Ownership = Ownership.JOINT
    user_id: int | None = None


class RecurringService:
    def __init__(self, db: Database):
        self._db = db

    def list(self) -> list[RecurringExpense]:
        with self._db.session() as s:
            return list(s.scalars(select(RecurringExpense).order_by(RecurringExpense.active.desc(), RecurringExpense.concept)))

    def save(self, data: RecurringData, recurring_id: int | None = None, today: date | None = None) -> int:
        """Cambiar importe o fechas solo afecta a los pagos que aún no se han hecho."""
        concept = " ".join(data.concept.split())[:200]
        if not concept:
            raise AppError("error.concept_required")
        if data.amount <= 0 or data.amount != round(data.amount, CURRENCIES[data.currency]):
            raise AppError("error.amount_invalid")
        if data.end and data.end < data.first:
            raise AppError("error.period_order")
        if data.ownership == Ownership.INDIVIDUAL and not data.user_id:
            raise AppError("error.person_required")
        with self._db.session() as s:
            row = s.get(RecurringExpense, recurring_id) if recurring_id else RecurringExpense()
            row.concept, row.amount, row.currency, row.amount_is_estimate = concept, data.amount, data.currency, data.estimate
            row.frequency_unit, row.frequency_interval = data.unit, data.interval
            row.first_payment_date, row.end_date, row.prorate = data.first, data.end, data.prorate
            row.category_id, row.merchant_id, row.account_id = data.category_id, data.merchant_id, data.account_id
            row.ownership, row.user_id = data.ownership, data.user_id if data.ownership == Ownership.INDIVIDUAL else None
            s.add(row)
            s.flush()
            self._forget_open(s, row.id)
            saved = row.id
        self.sync(today)
        return saved

    def set_active(self, recurring_id: int, active: bool, today: date | None = None) -> None:
        with self._db.session() as s:
            s.get(RecurringExpense, recurring_id).active = active
            if not active:
                self._forget_open(s, recurring_id)
        self.sync(today)

    @staticmethod
    def _forget_open(s: Session, recurring_id: int) -> None:
        """Las previsiones sin pagar son un cálculo, no un dato: se rehacen. Lo pagado y lo descartado se conserva."""
        for p in s.scalars(select(ScheduledPayment).where(
                ScheduledPayment.recurring_id == recurring_id,
                ScheduledPayment.status.in_((PaymentStatus.FORECAST, PaymentStatus.PENDING)))):
            s.delete(p)
        s.flush()

    # --- pagos previstos -----------------------------------------------------------------
    def sync(self, today: date | None = None) -> int:
        """Prepara los próximos pagos y enlaza los que ya tienen su movimiento. Devuelve cuántos ha enlazado."""
        today, linked = today or date.today(), 0
        with self._db.session() as s:
            free = {p.id: p for p in self._payments(s, unlinked=True)}
            existing = {(p.recurring_id, p.due_date): p for p in s.scalars(select(ScheduledPayment))}
            for r in s.scalars(select(RecurringExpense).where(RecurringExpense.active)):
                for day, last in occurrences(r.first_payment_date, r.frequency_unit, r.frequency_interval,
                                             add_months(today, HORIZON), r.end_date):
                    payment = existing.pop((r.id, day), None)
                    if payment and payment.status not in (PaymentStatus.FORECAST, PaymentStatus.PENDING):
                        continue
                    found = match(self._due(r, day), free.values())
                    # De fechas pasadas solo interesa lo que se pagó: crear hoy un alquiler no lo convierte en moroso.
                    if payment is None and not found and day < today - timedelta(days=7):
                        continue
                    if payment is None:
                        payment = ScheduledPayment(recurring_id=r.id, concept=r.concept, due_date=day, expected_amount=r.amount,
                                                   currency=r.currency, category_id=r.category_id, account_id=r.account_id,
                                                   period_start=day if r.prorate else None, period_end=last if r.prorate else None)
                        s.add(payment)
                    if found:
                        self._pay(s, payment, free.pop(found.id).id)
                        linked += 1
            for payment in existing.values():  # los sueltos, sin gasto recurrente
                if payment.recurring_id is None and payment.status in (PaymentStatus.FORECAST, PaymentStatus.PENDING):
                    if found := match(self._due_of(payment), free.values()):
                        self._pay(s, payment, free.pop(found.id).id)
                        linked += 1
        return linked

    @staticmethod
    def _due(r: RecurringExpense, day: date) -> Due:
        return Due(day, r.amount, r.currency, concept_key(r.concept), r.amount_is_estimate,
                   r.frequency_unit == FrequencyUnit.WEEK, r.account_id, r.category_id, r.merchant_id)

    @staticmethod
    def _due_of(p: ScheduledPayment) -> Due:
        return Due(p.due_date, p.expected_amount, p.currency, concept_key(p.concept), account_id=p.account_id,
                   category_id=p.category_id)

    @staticmethod
    def _payments(s: Session, unlinked: bool = False) -> Iterable[Payment]:
        query = select(Transaction).where(Transaction.type == TransactionType.EXPENSE, Transaction.voided_at.is_(None),
                                          Transaction.amount < 0)
        if unlinked:
            query = query.where(Transaction.id.not_in(
                select(ScheduledPayment.transaction_id).where(ScheduledPayment.transaction_id.is_not(None))))
        for t in s.scalars(query):
            yield Payment(t.id, t.operation_date, -t.amount, t.currency, t.normalized_concept,
                          concept_key(t.normalized_concept), t.account_id, t.card_id, t.category_id, t.merchant_id)

    @staticmethod
    def _pay(s: Session, payment: ScheduledPayment, transaction_id: int) -> None:
        """El movimiento real hereda la categoría y el periodo si no los tenía."""
        t = s.get(Transaction, transaction_id)
        payment.status, payment.transaction_id = PaymentStatus.PAID, t.id
        if payment.period_start and not t.accrual_start:
            t.accrual_start, t.accrual_end = payment.period_start, payment.period_end
        if payment.category_id and not t.category_id:
            t.category_id, t.classification_status = payment.category_id, ClassificationStatus.USER
        recurring = s.get(RecurringExpense, payment.recurring_id or 0)
        if recurring and recurring.merchant_id and not t.merchant_id:
            t.merchant_id = recurring.merchant_id
        s.flush()

    def suggestions(self, today: date | None = None) -> list[Suggestion]:
        """Pagos que se repiten y aún no están en la lista."""
        with self._db.session() as s:
            known = {concept_key(r.concept) for r in s.scalars(select(RecurringExpense))}
            found = suggest(self._payments(s, unlinked=True), today or date.today())
        return [x for x in found if x.last.key not in known and concept_key(x.concept) not in known]

    def options(self, payment_id: int) -> list[Transaction]:
        """Movimientos que podrían ser ese pago, para elegir a mano."""
        with self._db.session() as s:
            due = self._due_of(s.get(ScheduledPayment, payment_id))
            found = candidates(due, self._payments(s, unlinked=True), Decimal("0.5"))
            return [s.get(Transaction, p.id) for p in found[:20]]

    def pay(self, payment_id: int, transaction_id: int) -> None:
        with self._db.session() as s:
            if s.scalar(select(ScheduledPayment.id).where(ScheduledPayment.transaction_id == transaction_id)):
                raise AppError("error.already_linked")
            self._pay(s, s.get(ScheduledPayment, payment_id), transaction_id)
