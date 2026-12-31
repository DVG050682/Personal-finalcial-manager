"""Movimientos y lo que cuelga de ellos: documentos de origen, reparto y vínculos."""
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import CheckConstraint, ForeignKey, Index, String, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ...core.enums import ClassificationStatus, LinkKind, LinkStatus, Origin, Ownership, TransactionType
from ..types import UtcDateTime, enum_type, money, percent
from .base import Base, IdMixin, TimestampMixin


class Transaction(IdMixin, TimestampMixin, Base):
    """Movimiento real. Importe negativo: sale dinero; positivo: entra."""
    __tablename__ = "transactions"
    __table_args__ = (
        CheckConstraint("typeof(amount) = 'integer'", name="amount_exact"),
        CheckConstraint("(type <> 'expense' OR amount <= 0) AND (type NOT IN ('income', 'refund') OR amount >= 0)",
                        name="amount_sign"),
        CheckConstraint("length(currency) = 3", name="currency"),
        CheckConstraint("(original_amount IS NULL) = (original_currency IS NULL)", name="original_pair"),
        CheckConstraint("(accrual_start IS NULL) = (accrual_end IS NULL) AND "
                        "(accrual_start IS NULL OR accrual_start <= accrual_end)", name="accrual"),
        CheckConstraint("ownership <> 'individual' OR user_id IS NOT NULL", name="individual_user"),
        Index("ix_transactions_account_date", "account_id", "operation_date"),
        Index("ix_transactions_category_date", "category_id", "operation_date"),
        Index("ix_transactions_merchant_date", "merchant_id", "operation_date"),
        Index("ix_transactions_bank_reference", "account_id", "bank_reference",
              sqlite_where=text("bank_reference IS NOT NULL")),
    )
    operation_date: Mapped[date] = mapped_column(index=True)
    booking_date: Mapped[date | None]
    original_concept: Mapped[str] = mapped_column(String(500))
    normalized_concept: Mapped[str] = mapped_column(String(500))
    amount: Mapped[Decimal] = mapped_column(money())
    currency: Mapped[str] = mapped_column(String(3))
    original_amount: Mapped[Decimal | None] = mapped_column(money())  # compra en otra moneda
    original_currency: Mapped[str | None] = mapped_column(String(3))
    balance_after: Mapped[Decimal | None] = mapped_column(money())
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"))
    card_id: Mapped[int | None] = mapped_column(ForeignKey("cards.id"), index=True)
    ownership: Mapped[Ownership] = mapped_column(enum_type(Ownership, "ownership"))
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), index=True)
    type: Mapped[TransactionType] = mapped_column(enum_type(TransactionType, "type"), index=True)
    category_id: Mapped[int | None] = mapped_column(ForeignKey("categories.id"))
    merchant_id: Mapped[int | None] = mapped_column(ForeignKey("merchants.id"))
    classification_status: Mapped[ClassificationStatus] = mapped_column(
        enum_type(ClassificationStatus, "classification_status"), default=ClassificationStatus.PENDING, index=True)
    classification_confidence: Mapped[Decimal | None] = mapped_column(percent())
    rule_id: Mapped[int | None] = mapped_column(ForeignKey("classification_rules.id"), index=True)
    origin: Mapped[Origin] = mapped_column(enum_type(Origin, "origin"))
    bank_reference: Mapped[str | None] = mapped_column(String(120))
    fingerprint: Mapped[str] = mapped_column(String(64), index=True)  # no única: hay compras idénticas legítimas
    accrual_start: Mapped[date | None]  # periodo al que corresponde, para prorratear
    accrual_end: Mapped[date | None]
    notes: Mapped[str | None] = mapped_column(String(1000))
    voided_at: Mapped[datetime | None] = mapped_column(UtcDateTime)  # anulado: se conserva, pero no cuenta

    sources: Mapped[list["TransactionSource"]] = relationship(
        back_populates="transaction", order_by="TransactionSource.id", passive_deletes="all")
    shares: Mapped[list["TransactionShare"]] = relationship(cascade="all, delete-orphan")


class TransactionSource(IdMixin, Base):
    """Documento y fila donde aparece un movimiento. Varios si los extractos se solapan."""
    __tablename__ = "transaction_sources"
    __table_args__ = (UniqueConstraint("import_file_id", "row_number"),)
    transaction_id: Mapped[int] = mapped_column(ForeignKey("transactions.id"), index=True)
    import_file_id: Mapped[int] = mapped_column(ForeignKey("import_files.id"))
    row_number: Mapped[int]
    source_locator: Mapped[str | None] = mapped_column(String(80))
    raw_text: Mapped[str] = mapped_column(String(2000))

    transaction: Mapped[Transaction] = relationship(back_populates="sources")


class TransactionShare(Base):
    """Parte de cada persona en un gasto compartido."""
    __tablename__ = "transaction_shares"
    __table_args__ = (CheckConstraint("percent > 0 AND percent <= 10000", name="percent"),)
    transaction_id: Mapped[int] = mapped_column(ForeignKey("transactions.id", ondelete="CASCADE"), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), primary_key=True, index=True)
    percent: Mapped[Decimal] = mapped_column(percent())


_ONE_TO_ONE = "status = 'confirmed' AND kind <> 'refund'"


class Transfer(IdMixin, TimestampMixin, Base):
    """Une dos movimientos de una misma operación. En un reembolso, la compra y su devolución."""
    __tablename__ = "transfers"
    __table_args__ = (
        UniqueConstraint("out_transaction_id", "in_transaction_id"),
        CheckConstraint("in_transaction_id IS NULL OR out_transaction_id <> in_transaction_id", name="different"),
        CheckConstraint("in_transaction_id IS NOT NULL OR kind = 'card_payment'", name="counterpart"),
        CheckConstraint("(period_start IS NULL) = (period_end IS NULL) AND "
                        "(period_start IS NULL OR period_start <= period_end)", name="period"),
        # Un movimiento solo puede formar parte de una transferencia confirmada.
        Index("uq_transfers_confirmed_out", "out_transaction_id", unique=True, sqlite_where=text(_ONE_TO_ONE)),
        Index("uq_transfers_confirmed_in", "in_transaction_id", unique=True, sqlite_where=text(_ONE_TO_ONE)),
        Index("ix_transfers_in_transaction_id", "in_transaction_id"),
    )
    kind: Mapped[LinkKind] = mapped_column(enum_type(LinkKind, "kind"))
    status: Mapped[LinkStatus] = mapped_column(enum_type(LinkStatus, "status"), default=LinkStatus.PROPOSED)
    out_transaction_id: Mapped[int] = mapped_column(ForeignKey("transactions.id"))
    in_transaction_id: Mapped[int | None] = mapped_column(ForeignKey("transactions.id"))
    card_id: Mapped[int | None] = mapped_column(ForeignKey("cards.id"))  # tarjeta y periodo que se liquidan
    period_start: Mapped[date | None]
    period_end: Mapped[date | None]
    confidence: Mapped[Decimal | None] = mapped_column(percent())
