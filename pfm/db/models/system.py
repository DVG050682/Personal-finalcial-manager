"""Ajustes, registro de cambios, cambio de divisa y estado de los informes."""
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import JSON, CheckConstraint, Index, String
from sqlalchemy.orm import Mapped, mapped_column

from ...core.enums import AuditAction
from ..types import ScaledDecimal, UtcDateTime, enum_type, utc_now
from .base import Base, IdMixin


class Setting(Base):
    __tablename__ = "settings"
    key: Mapped[str] = mapped_column(String(80), primary_key=True)
    value: Mapped[Any] = mapped_column(JSON)


class AuditLog(IdMixin, Base):
    __tablename__ = "audit_log"
    __table_args__ = (Index("ix_audit_log_entity", "entity", "entity_id"),)
    at: Mapped[datetime] = mapped_column(UtcDateTime, default=utc_now, index=True)
    entity: Mapped[str] = mapped_column(String(60))
    entity_id: Mapped[str] = mapped_column(String(80))
    action: Mapped[AuditAction] = mapped_column(enum_type(AuditAction, "action"))
    changes: Mapped[dict] = mapped_column(JSON)  # {campo: [antes, después]}


class ExchangeRate(Base):
    """1 unidad de `base` = `rate` unidades de `quote`."""
    __tablename__ = "exchange_rates"
    __table_args__ = (CheckConstraint("rate > 0", name="rate"),)
    day: Mapped[date] = mapped_column(primary_key=True)
    base: Mapped[str] = mapped_column(String(3), primary_key=True)
    quote: Mapped[str] = mapped_column(String(3), primary_key=True)
    rate: Mapped[Decimal] = mapped_column(ScaledDecimal(8))


class ReportFile(Base):
    """Un Excel por idioma y su copia en Google Drive."""
    __tablename__ = "report_files"
    language: Mapped[str] = mapped_column(String(5), primary_key=True)
    path: Mapped[str] = mapped_column(String(1024))
    sha256: Mapped[str | None] = mapped_column(String(64))
    generated_at: Mapped[datetime | None] = mapped_column(UtcDateTime)
    drive_file_id: Mapped[str | None] = mapped_column(String(120))
    drive_revision: Mapped[str | None] = mapped_column(String(120))  # para no pisar cambios ajenos
    synced_at: Mapped[datetime | None] = mapped_column(UtcDateTime)
    last_error: Mapped[str | None] = mapped_column(String(500))
