"""Valores cerrados que se guardan en la base de datos. No cambiar los textos: hay datos que los usan."""
from enum import StrEnum


class AccountType(StrEnum):
    CHECKING = "checking"
    SAVINGS = "savings"
    CASH = "cash"
    INVESTMENT = "investment"
    OTHER = "other"


class CardType(StrEnum):
    CREDIT = "credit"
    DEBIT = "debit"
    PREPAID = "prepaid"


class FileFormat(StrEnum):
    PDF = "pdf"
    XLSX = "xlsx"
    XLS = "xls"
    CSV = "csv"
    ODS = "ods"
    TXT = "txt"


class ImportMode(StrEnum):
    HISTORICAL = "historical"
    MONTHLY = "monthly"


class BatchStatus(StrEnum):
    READING = "reading"
    REVIEW = "review"
    CONFIRMED = "confirmed"
    CANCELLED = "cancelled"
    FAILED = "failed"


class ImportFileStatus(StrEnum):
    PENDING = "pending"
    READ = "read"
    IMPORTED = "imported"
    ERROR = "error"
    CANCELLED = "cancelled"


class DuplicateStatus(StrEnum):
    NEW = "new"
    POSSIBLE = "possible"
    CONFIRMED = "confirmed"
    UPDATE = "update"


class StagedDecision(StrEnum):
    """Qué hacer con la fila al confirmar. PENDING: falta que decida el usuario."""
    PENDING = "pending"
    IMPORT = "import"
    SKIP = "skip"
    UPDATE_EXISTING = "update_existing"


class TransactionType(StrEnum):
    EXPENSE = "expense"
    INCOME = "income"
    TRANSFER = "transfer"
    CARD_PAYMENT = "card_payment"
    SAVINGS = "savings"
    CASH_WITHDRAWAL = "cash_withdrawal"
    REFUND = "refund"


# Ni gasto ni ingreso: dinero que cambia de sitio.
OUTSIDE_SPENDING = (TransactionType.TRANSFER, TransactionType.CARD_PAYMENT, TransactionType.SAVINGS,
                    TransactionType.CASH_WITHDRAWAL)


class Ownership(StrEnum):
    INDIVIDUAL = "individual"
    JOINT = "joint"
    SHARED = "shared"


class Origin(StrEnum):
    IMPORTED = "imported"
    MANUAL = "manual"


class ClassificationStatus(StrEnum):
    PENDING = "pending"
    RULE = "rule"
    AI = "ai"
    USER = "user"
    AMBIGUOUS = "ambiguous"
    UNKNOWN = "unknown"


class CategoryKind(StrEnum):
    EXPENSE = "expense"
    INCOME = "income"


class RuleMatch(StrEnum):
    EXACT = "exact"
    KEYWORD = "keyword"
    REGEX = "regex"
    MERCHANT = "merchant"


class RuleOrigin(StrEnum):
    SYSTEM = "system"
    USER = "user"
    LEARNED = "learned"


class AIStatus(StrEnum):
    IDENTIFIED = "identified"
    AMBIGUOUS = "ambiguous"
    UNKNOWN = "unknown"


class LinkKind(StrEnum):
    INTERNAL = "internal"
    CARD_PAYMENT = "card_payment"
    SAVINGS = "savings"
    CASH = "cash"
    REFUND = "refund"


class LinkStatus(StrEnum):
    PROPOSED = "proposed"
    CONFIRMED = "confirmed"
    REJECTED = "rejected"


class FrequencyUnit(StrEnum):
    WEEK = "week"
    MONTH = "month"
    YEAR = "year"


class PaymentStatus(StrEnum):
    """«Vencido» no se guarda: es un pago sin pagar cuya fecha ya pasó."""
    FORECAST = "forecast"
    PENDING = "pending"
    PAID = "paid"
    CANCELLED = "cancelled"


class BudgetPeriod(StrEnum):
    MONTHLY = "monthly"
    ANNUAL = "annual"


class AuditAction(StrEnum):
    CREATE = "create"
    UPDATE = "update"
    DELETE = "delete"
