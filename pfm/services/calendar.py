"""Calendario de pagos. Nada de lo que hay aquí es un gasto hasta que se enlaza con un movimiento."""
from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal
from enum import StrEnum

from sqlalchemy import select

from ..core.currencies import CURRENCIES
from ..core.enums import PaymentStatus, TransactionType
from ..core.errors import AppError
from ..db.engine import Database
from ..db.models import ScheduledPayment
from .movements import MovementData, MovementService
from .recurring import RecurringService

OPEN = (PaymentStatus.FORECAST, PaymentStatus.PENDING)
SOON = timedelta(days=30)


class PaymentState(StrEnum):
    """Lo que se enseña. «Vencido», «pendiente» y «previsto» dependen del día en que se mira."""
    OVERDUE = "overdue"
    PENDING = "pending"
    FORECAST = "forecast"
    PAID = "paid"
    CANCELLED = "cancelled"


def state(payment: ScheduledPayment, today: date) -> PaymentState:
    if payment.status not in OPEN:
        return PaymentState(payment.status)
    if payment.due_date < today:
        return PaymentState.OVERDUE
    return PaymentState.PENDING if payment.due_date <= today + SOON else PaymentState.FORECAST


class CalendarService:
    def __init__(self, db: Database, recurring: RecurringService, movements: MovementService):
        self._db, self._recurring, self._movements = db, recurring, movements

    def list(self, days: int | None = 90, closed: bool = False, today: date | None = None) -> list[ScheduledPayment]:
        """Lo vencido y lo que toca pagar en `days` días. Con `closed`, también lo pagado y lo descartado."""
        query = select(ScheduledPayment)
        if days is not None:
            query = query.where(ScheduledPayment.due_date <= (today or date.today()) + timedelta(days=days))
        if not closed:
            query = query.where(ScheduledPayment.status.in_(OPEN))
        with self._db.session() as s:
            return list(s.scalars(query.order_by(ScheduledPayment.due_date, ScheduledPayment.id)))

    def expected(self, today: date | None = None) -> dict[int, dict[str, Decimal]]:
        """Por pagar en 30, 60 y 90 días, por moneda. Incluye lo vencido."""
        today = today or date.today()
        payments, result = self.list(90, today=today), {}
        for days in (30, 60, 90):
            sums: dict[str, Decimal] = defaultdict(Decimal)
            for p in payments:
                if p.due_date <= today + timedelta(days=days):
                    sums[p.currency] += p.expected_amount
            result[days] = dict(sums)
        return result

    def save(self, concept: str, due: date, amount: Decimal, currency: str, category_id: int | None = None,
             account_id: int | None = None, period: tuple[date, date] | None = None, payment_id: int | None = None) -> int:
        """Pago suelto, o cambios en uno previsto."""
        concept = " ".join(concept.split())[:200]
        if not concept:
            raise AppError("error.concept_required")
        if amount <= 0 or amount != round(amount, CURRENCIES[currency]):
            raise AppError("error.amount_invalid")
        if period and period[0] > period[1]:
            raise AppError("error.period_order")
        with self._db.session() as s:
            row = s.get(ScheduledPayment, payment_id) if payment_id else ScheduledPayment()
            if payment_id and row.status not in OPEN:
                raise AppError("error.payment_closed")
            if row.recurring_id and row.due_date != due:
                raise AppError("error.payment_date")  # la fecha sale de la frecuencia: con otra, se duplicaría
            row.concept, row.due_date, row.expected_amount, row.currency = concept, due, amount, currency
            row.category_id, row.account_id = category_id, account_id
            row.period_start, row.period_end = period or (None, None)
            s.add(row)
            s.flush()
            saved = row.id
        self._recurring.sync()
        return saved

    def set_cancelled(self, payment_id: int, cancelled: bool) -> None:
        with self._db.session() as s:
            row = s.get(ScheduledPayment, payment_id)
            if row.status == PaymentStatus.PAID:
                raise AppError("error.payment_closed")
            row.status = PaymentStatus.CANCELLED if cancelled else PaymentStatus.PENDING

    def unpay(self, payment_id: int) -> None:
        """El enlace era un error. El movimiento no cambia."""
        with self._db.session() as s:
            row = s.get(ScheduledPayment, payment_id)
            row.transaction_id, row.status = None, PaymentStatus.PENDING

    def pay_by_hand(self, payment_id: int, day: date, amount: Decimal, account_id: int) -> None:
        """Crea el movimiento, para lo que se paga en efectivo o aún no está importado."""
        with self._db.session() as s:
            row = s.get(ScheduledPayment, payment_id)
        if row.status not in OPEN:
            raise AppError("error.payment_closed")
        movement = self._movements.save(MovementData(day, row.concept, -abs(amount), account_id, TransactionType.EXPENSE,
                                                     row.category_id))
        self._recurring.pay(payment_id, movement)
