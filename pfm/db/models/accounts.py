"""Personas, bancos, cuentas y tarjetas."""
from sqlalchemy import CheckConstraint, Column, ForeignKey, String, Table
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ...core.enums import AccountType, CardType
from ..types import enum_type
from .base import Base, IdMixin, TimestampMixin

account_holders = Table(
    "account_holders", Base.metadata,
    Column("account_id", ForeignKey("accounts.id", ondelete="CASCADE"), primary_key=True),
    Column("user_id", ForeignKey("users.id"), primary_key=True, index=True),
)


class User(IdMixin, TimestampMixin, Base):
    __tablename__ = "users"
    name: Mapped[str] = mapped_column(String(80), unique=True)
    active: Mapped[bool] = mapped_column(default=True)


class Bank(IdMixin, TimestampMixin, Base):
    __tablename__ = "banks"
    name: Mapped[str] = mapped_column(String(80), unique=True)


class Account(IdMixin, TimestampMixin, Base):
    __tablename__ = "accounts"
    __table_args__ = (CheckConstraint("length(currency) = 3", name="currency"),)
    name: Mapped[str] = mapped_column(String(80), unique=True)
    bank_id: Mapped[int | None] = mapped_column(ForeignKey("banks.id"), index=True)  # vacío: efectivo
    type: Mapped[AccountType] = mapped_column(enum_type(AccountType, "type"))
    currency: Mapped[str] = mapped_column(String(3))
    iban_hash: Mapped[str | None] = mapped_column(String(64), unique=True)
    iban_last4: Mapped[str | None] = mapped_column(String(4))
    active: Mapped[bool] = mapped_column(default=True)

    bank: Mapped[Bank | None] = relationship()
    holders: Mapped[list[User]] = relationship(secondary=account_holders, order_by=User.id)


class Card(IdMixin, TimestampMixin, Base):
    __tablename__ = "cards"
    __table_args__ = (
        CheckConstraint("last4 IS NULL OR (length(last4) = 4 AND last4 NOT GLOB '*[^0-9]*')", name="last4"),)
    name: Mapped[str] = mapped_column(String(80), unique=True)
    bank_id: Mapped[int | None] = mapped_column(ForeignKey("banks.id"), index=True)
    type: Mapped[CardType] = mapped_column(enum_type(CardType, "type"))
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), index=True)  # donde se liquida
    holder_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    last4: Mapped[str | None] = mapped_column(String(4))
    active: Mapped[bool] = mapped_column(default=True)

    bank: Mapped[Bank | None] = relationship()
    account: Mapped[Account] = relationship()
    holder: Mapped[User] = relationship()
