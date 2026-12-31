"""Gastos recurrentes, calendario de pagos y presupuestos."""
from datetime import date
from decimal import Decimal

from sqlalchemy import CheckConstraint, ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ...core.enums import BudgetPeriod, FrequencyUnit, Ownership, PaymentStatus
from ..types import enum_type, money
from .base import Base, IdMixin, TimestampMixin


class RecurringExpense(IdMixin, TimestampMixin, Base):
    """Cada `frequency_interval` semanas, meses o años desde `first_payment_date`. Importe en positivo."""
    __tablename__ = "recurring_expenses"
    __table_args__ = (
        CheckConstraint("typeof(amount) = 'integer' AND amount >= 0", name="amount"),
        CheckConstraint("frequency_interval >= 1", name="interval"),
        CheckConstraint("end_date IS NULL OR end_date >= first_payment_date", name="dates"),
        CheckConstraint("ownership <> 'individual' OR user_id IS NOT NULL", name="individual_user"),
    )
    concept: Mapped[str] = mapped_column(String(200))
    category_id: Mapped[int | None] = mapped_column(ForeignKey("categories.id"), index=True)
    merchant_id: Mapped[int | None] = mapped_column(ForeignKey("merchants.id"), index=True)
    amount: Mapped[Decimal] = mapped_column(money())
    amount_is_estimate: Mapped[bool] = mapped_column(default=False)
    currency: Mapped[str] = mapped_column(String(3))
    frequency_unit: Mapped[FrequencyUnit] = mapped_column(enum_type(FrequencyUnit, "frequency_unit"))
    frequency_interval: Mapped[int] = mapped_column(default=1)
    first_payment_date: Mapped[date]
    end_date: Mapped[date | None]
    prorate: Mapped[bool] = mapped_column(default=False)  # repartir entre los meses del periodo
    account_id: Mapped[int | None] = mapped_column(ForeignKey("accounts.id"), index=True)
    card_id: Mapped[int | None] = mapped_column(ForeignKey("cards.id"))
    ownership: Mapped[Ownership] = mapped_column(enum_type(Ownership, "ownership"))
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    active: Mapped[bool] = mapped_column(default=True)


class ScheduledPayment(IdMixin, TimestampMixin, Base):
    """Pago del calendario. No es un gasto hasta enlazarlo con su movimiento real."""
    __tablename__ = "scheduled_payments"
    __table_args__ = (
        UniqueConstraint("recurring_id", "due_date"),
        CheckConstraint("typeof(expected_amount) = 'integer' AND expected_amount >= 0", name="amount"),
        CheckConstraint("(status = 'paid') = (transaction_id IS NOT NULL)", name="paid"),
        CheckConstraint("(period_start IS NULL) = (period_end IS NULL) AND "
                        "(period_start IS NULL OR period_start <= period_end)", name="period"),
    )
    recurring_id: Mapped[int | None] = mapped_column(ForeignKey("recurring_expenses.id"))
    concept: Mapped[str] = mapped_column(String(200))
    due_date: Mapped[date] = mapped_column(index=True)
    expected_amount: Mapped[Decimal] = mapped_column(money())
    currency: Mapped[str] = mapped_column(String(3))
    category_id: Mapped[int | None] = mapped_column(ForeignKey("categories.id"), index=True)
    account_id: Mapped[int | None] = mapped_column(ForeignKey("accounts.id"), index=True)
    status: Mapped[PaymentStatus] = mapped_column(enum_type(PaymentStatus, "status"), default=PaymentStatus.FORECAST)
    period_start: Mapped[date | None]
    period_end: Mapped[date | None]
    transaction_id: Mapped[int | None] = mapped_column(ForeignKey("transactions.id"), unique=True)


class Budget(IdMixin, TimestampMixin, Base):
    """Sin categoría: gasto total. Sin persona: presupuesto familiar."""
    __tablename__ = "budgets"
    __table_args__ = (
        CheckConstraint("typeof(amount) = 'integer' AND amount >= 0", name="amount"),
        CheckConstraint("valid_to IS NULL OR valid_to >= valid_from", name="dates"),
    )
    category_id: Mapped[int | None] = mapped_column(ForeignKey("categories.id"), index=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), index=True)
    period: Mapped[BudgetPeriod] = mapped_column(enum_type(BudgetPeriod, "period"))
    amount: Mapped[Decimal] = mapped_column(money())
    currency: Mapped[str] = mapped_column(String(3))
    valid_from: Mapped[date]
    valid_to: Mapped[date | None]

    alerts: Mapped[list["BudgetAlert"]] = relationship(cascade="all, delete-orphan")


class BudgetAlert(Base):
    __tablename__ = "budget_alerts"
    __table_args__ = (CheckConstraint("threshold > 0", name="threshold"),)
    budget_id: Mapped[int] = mapped_column(ForeignKey("budgets.id", ondelete="CASCADE"), primary_key=True)
    threshold: Mapped[int] = mapped_column(primary_key=True)  # 70, 90, 100…
