"""Importaciones: lotes, documentos, perfiles bancarios y filas pendientes de revisar."""
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import JSON, CheckConstraint, ForeignKey, Index, String, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ...core.enums import (BatchStatus, ClassificationStatus, DuplicateStatus, FileFormat, ImportFileStatus, ImportMode,
                           StagedDecision, TransactionType)
from ..types import UtcDateTime, enum_type, money, percent, utc_now
from .base import Base, IdMixin, TimestampMixin


class BankProfile(IdMixin, TimestampMixin, Base):
    """Cómo leer los documentos de un banco: columnas, formato de fecha y de número."""
    __tablename__ = "bank_profiles"
    __table_args__ = (UniqueConstraint("name", "version"),)
    bank_id: Mapped[int | None] = mapped_column(ForeignKey("banks.id"), index=True)
    name: Mapped[str] = mapped_column(String(80))
    version: Mapped[int] = mapped_column(default=1)
    format: Mapped[FileFormat] = mapped_column(enum_type(FileFormat, "format"))
    signature: Mapped[str | None] = mapped_column(String(64), index=True)  # huella de las cabeceras
    mapping: Mapped[dict] = mapped_column(JSON)
    active: Mapped[bool] = mapped_column(default=True)


class ImportBatch(IdMixin, TimestampMixin, Base):
    """Una importación, con uno o varios documentos. Es el historial de importaciones."""
    __tablename__ = "import_batches"
    mode: Mapped[ImportMode] = mapped_column(enum_type(ImportMode, "mode"))
    status: Mapped[BatchStatus] = mapped_column(
        enum_type(BatchStatus, "status"), default=BatchStatus.READING, index=True)
    finished_at: Mapped[datetime | None] = mapped_column(UtcDateTime)
    summary: Mapped[dict | None] = mapped_column(JSON)  # recuento final, tal como se mostró

    files: Mapped[list["ImportFile"]] = relationship(back_populates="batch", order_by="ImportFile.id")


class ImportFile(IdMixin, Base):
    __tablename__ = "import_files"
    __table_args__ = (
        # Un documento cancelado o con error se puede volver a intentar; uno importado, no.
        Index("uq_import_files_imported_sha256", "sha256", unique=True, sqlite_where=text("status = 'imported'")),
    )
    batch_id: Mapped[int] = mapped_column(ForeignKey("import_batches.id"), index=True)
    original_name: Mapped[str] = mapped_column(String(255))
    source_path: Mapped[str] = mapped_column(String(1024))
    format: Mapped[FileFormat] = mapped_column(enum_type(FileFormat, "format"))
    sha256: Mapped[str] = mapped_column(String(64), index=True)
    bank_id: Mapped[int | None] = mapped_column(ForeignKey("banks.id"))
    account_id: Mapped[int | None] = mapped_column(ForeignKey("accounts.id"))
    card_id: Mapped[int | None] = mapped_column(ForeignKey("cards.id"))
    profile_id: Mapped[int | None] = mapped_column(ForeignKey("bank_profiles.id"))
    status: Mapped[ImportFileStatus] = mapped_column(
        enum_type(ImportFileStatus, "status"), default=ImportFileStatus.PENDING)
    used_ocr: Mapped[bool] = mapped_column(default=False)
    period_start: Mapped[date | None]
    period_end: Mapped[date | None]
    opening_balance: Mapped[Decimal | None] = mapped_column(money())
    closing_balance: Mapped[Decimal | None] = mapped_column(money())
    rows_found: Mapped[int] = mapped_column(default=0)
    rows_imported: Mapped[int] = mapped_column(default=0)
    result: Mapped[str | None] = mapped_column(String(500))
    warnings: Mapped[dict | None] = mapped_column(JSON)  # filas ignoradas, saltos de saldo, hojas sin leer
    imported_at: Mapped[datetime] = mapped_column(UtcDateTime, default=utc_now)

    batch: Mapped[ImportBatch] = relationship(back_populates="files")


class StagedTransaction(IdMixin, Base):
    """Fila leída, editable, que aún no es un movimiento. Admite huecos: puede faltar un dato por corregir."""
    __tablename__ = "staged_transactions"
    __table_args__ = (
        UniqueConstraint("import_file_id", "row_number"),
        CheckConstraint("amount IS NULL OR typeof(amount) = 'integer'", name="amount_exact"),
    )
    import_file_id: Mapped[int] = mapped_column(ForeignKey("import_files.id", ondelete="CASCADE"))
    row_number: Mapped[int]
    source_locator: Mapped[str | None] = mapped_column(String(80))  # página, hoja o línea
    raw: Mapped[dict] = mapped_column(JSON)  # lo leído, sin tocar
    operation_date: Mapped[date | None]
    booking_date: Mapped[date | None]
    concept: Mapped[str | None] = mapped_column(String(500))
    normalized_concept: Mapped[str | None] = mapped_column(String(500))
    amount: Mapped[Decimal | None] = mapped_column(money())
    currency: Mapped[str | None] = mapped_column(String(3))
    balance_after: Mapped[Decimal | None] = mapped_column(money())
    bank_reference: Mapped[str | None] = mapped_column(String(120))
    account_id: Mapped[int | None] = mapped_column(ForeignKey("accounts.id"))
    card_id: Mapped[int | None] = mapped_column(ForeignKey("cards.id"))
    type: Mapped[TransactionType | None] = mapped_column(enum_type(TransactionType, "type"))
    category_id: Mapped[int | None] = mapped_column(ForeignKey("categories.id"))
    merchant_id: Mapped[int | None] = mapped_column(ForeignKey("merchants.id"))
    classification_status: Mapped[ClassificationStatus] = mapped_column(
        enum_type(ClassificationStatus, "classification_status"), default=ClassificationStatus.PENDING)
    fingerprint: Mapped[str | None] = mapped_column(String(64), index=True)
    duplicate_status: Mapped[DuplicateStatus | None] = mapped_column(enum_type(DuplicateStatus, "duplicate_status"))
    duplicate_confidence: Mapped[Decimal | None] = mapped_column(percent())
    duplicate_of_id: Mapped[int | None] = mapped_column(ForeignKey("transactions.id"))
    duplicate_of_staged_id: Mapped[int | None] = mapped_column(  # repetido entre dos archivos del mismo lote
        ForeignKey("staged_transactions.id", ondelete="SET NULL"))
    decision: Mapped[StagedDecision] = mapped_column(
        enum_type(StagedDecision, "decision"), default=StagedDecision.PENDING)
    decided_by_user: Mapped[bool] = mapped_column(default=False, server_default=text("0"))
    problems: Mapped[list | None] = mapped_column(JSON)
    transaction_id: Mapped[int | None] = mapped_column(ForeignKey("transactions.id"), index=True)  # al confirmar
