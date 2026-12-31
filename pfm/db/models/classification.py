"""Categorías, establecimientos, reglas y respuestas guardadas de la IA."""
from datetime import datetime
from decimal import Decimal

from sqlalchemy import CheckConstraint, ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ...core.enums import AIStatus, CategoryKind, RuleMatch, RuleOrigin, TransactionType
from ..types import UtcDateTime, enum_type, percent, utc_now
from .base import Base, IdMixin, TimestampMixin


class Category(IdMixin, TimestampMixin, Base):
    """Categoría o, si tiene `parent_id`, subcategoría. `code` no cambia nunca ni depende del idioma."""
    __tablename__ = "categories"
    __table_args__ = (CheckConstraint("parent_id IS NULL OR parent_id <> id", name="parent"),)
    code: Mapped[str] = mapped_column(String(80), unique=True)
    parent_id: Mapped[int | None] = mapped_column(ForeignKey("categories.id"), index=True)
    kind: Mapped[CategoryKind] = mapped_column(enum_type(CategoryKind, "kind"))
    is_system: Mapped[bool] = mapped_column(default=False)
    active: Mapped[bool] = mapped_column(default=True)
    position: Mapped[int] = mapped_column(default=0)

    translations: Mapped[list["CategoryTranslation"]] = relationship(cascade="all, delete-orphan")


class CategoryTranslation(Base):
    __tablename__ = "category_translations"
    category_id: Mapped[int] = mapped_column(ForeignKey("categories.id", ondelete="CASCADE"), primary_key=True)
    language: Mapped[str] = mapped_column(String(5), primary_key=True)
    name: Mapped[str] = mapped_column(String(80))


class Merchant(IdMixin, TimestampMixin, Base):
    __tablename__ = "merchants"
    name: Mapped[str] = mapped_column(String(120), unique=True)
    # Solo una sugerencia: en un mismo comercio se compran cosas de categorías distintas.
    default_category_id: Mapped[int | None] = mapped_column(ForeignKey("categories.id"), index=True)

    aliases: Mapped[list["MerchantAlias"]] = relationship(cascade="all, delete-orphan")


class MerchantAlias(IdMixin, Base):
    __tablename__ = "merchant_aliases"
    merchant_id: Mapped[int] = mapped_column(ForeignKey("merchants.id", ondelete="CASCADE"), index=True)
    normalized_concept: Mapped[str] = mapped_column(String(500), unique=True)


class ClassificationRule(IdMixin, TimestampMixin, Base):
    __tablename__ = "classification_rules"
    __table_args__ = (
        CheckConstraint("(match = 'merchant' AND match_merchant_id IS NOT NULL) OR "
                        "(match <> 'merchant' AND pattern IS NOT NULL)", name="target"),)
    match: Mapped[RuleMatch] = mapped_column(enum_type(RuleMatch, "match"))
    pattern: Mapped[str | None] = mapped_column(String(500), index=True)
    match_merchant_id: Mapped[int | None] = mapped_column(ForeignKey("merchants.id"), index=True)
    account_id: Mapped[int | None] = mapped_column(ForeignKey("accounts.id"))  # vacío: cualquiera
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    category_id: Mapped[int] = mapped_column(ForeignKey("categories.id"), index=True)
    merchant_id: Mapped[int | None] = mapped_column(ForeignKey("merchants.id"))  # establecimiento que asigna
    transaction_type: Mapped[TransactionType | None] = mapped_column(enum_type(TransactionType, "transaction_type"))
    origin: Mapped[RuleOrigin] = mapped_column(enum_type(RuleOrigin, "origin"))
    priority: Mapped[int] = mapped_column(default=0)
    active: Mapped[bool] = mapped_column(default=True)


class AIClassificationCache(IdMixin, Base):
    __tablename__ = "ai_classification_cache"
    __table_args__ = (UniqueConstraint("concept", "provider", "model", "taxonomy_hash"),)
    concept: Mapped[str] = mapped_column(String(500))  # ya anonimizado: exactamente lo que se envió
    provider: Mapped[str] = mapped_column(String(40))
    model: Mapped[str] = mapped_column(String(80))
    taxonomy_hash: Mapped[str] = mapped_column(String(64))  # cambia si cambian las categorías
    status: Mapped[AIStatus] = mapped_column(enum_type(AIStatus, "status"))
    category_id: Mapped[int | None] = mapped_column(ForeignKey("categories.id"), index=True)
    merchant_name: Mapped[str | None] = mapped_column(String(120))
    confidence: Mapped[Decimal | None] = mapped_column(percent())
    reason: Mapped[str | None] = mapped_column(String(500))
    created_at: Mapped[datetime] = mapped_column(UtcDateTime, default=utc_now)
