"""Tabla editable de las filas por revisar."""
from collections.abc import Callable
from dataclasses import dataclass

from PySide6.QtCore import QAbstractTableModel, QModelIndex, Qt
from PySide6.QtGui import QColor

from ..core.enums import DuplicateStatus, StagedDecision
from ..db.models import StagedTransaction
from ..i18n import tr
from ..services.imports import BLOCKING
from .common import format_amount, format_date

COLUMNS = ("date", "concept", "amount", "duplicate", "decision", "type", "category", "account", "currency",
           "classification", "file")
EDITABLE = {"date": "operation_date", "concept": "concept", "amount": "amount", "currency": "currency"}
_FIELDS = {"date", "concept", "amount", "currency"}


@dataclass
class Names:
    """Textos de lo que las filas guardan como identificador."""
    accounts: dict[int, str]
    banks: dict[int, str]
    cards: dict[int, str]
    categories: dict[int, str]
    files: dict[int, str]


class ReviewModel(QAbstractTableModel):
    def __init__(self, on_edit: Callable[[int, str, str], None]):
        super().__init__()
        self.on_edit = on_edit
        self.rows: list[StagedTransaction] = []
        self.names = Names({}, {}, {}, {}, {})

    def load(self, rows: list[StagedTransaction], names: Names) -> None:
        self.beginResetModel()
        self.rows, self.names = rows, names
        self.endResetModel()

    def text(self, row: StagedTransaction, column: str) -> str:
        match column:
            case "date":
                return format_date(row.operation_date)
            case "concept":
                return row.concept or ""
            case "amount":
                return format_amount(row.amount)
            case "currency":
                return row.currency or ""
            case "account":
                return self.names.cards.get(row.card_id) or self.names.accounts.get(row.account_id, "")
            case "bank":
                return self.names.banks.get(row.account_id, "")
            case "type":
                return tr(f"transaction_type.{row.type}") if row.type else ""
            case "category":
                return self.names.categories.get(row.category_id, "")
            case "classification":
                return tr(f"classification.{row.classification_status}")
            case "duplicate":
                return tr(f"duplicate.{row.duplicate_status}") if row.duplicate_status else ""
            case "decision":
                return tr(f"decision.{row.decision}")
            case "file":
                return self.names.files.get(row.import_file_id, "")
        raise KeyError(column)

    # --- Qt ------------------------------------------------------------------------------
    def rowCount(self, parent=QModelIndex()) -> int:
        return 0 if parent.isValid() else len(self.rows)

    def columnCount(self, parent=QModelIndex()) -> int:
        return 0 if parent.isValid() else len(COLUMNS)

    def headerData(self, section, orientation, role=Qt.ItemDataRole.DisplayRole):
        if orientation == Qt.Orientation.Horizontal and role == Qt.ItemDataRole.DisplayRole:
            name = COLUMNS[section]
            return tr(f"field.{name}" if name in _FIELDS else f"review.{name}")
        return None

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        row, column = self.rows[index.row()], COLUMNS[index.column()]
        problems = set(row.problems or ())
        if role in (Qt.ItemDataRole.DisplayRole, Qt.ItemDataRole.EditRole, Qt.ItemDataRole.ToolTipRole):
            return self.text(row, column)
        if role == Qt.ItemDataRole.TextAlignmentRole and column == "amount":
            return Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
        if role == Qt.ItemDataRole.BackgroundRole:
            if column in problems & BLOCKING:
                return QColor("#f8d0cc")
            if row.decision == StagedDecision.PENDING:
                return QColor("#fff3cd")
        if role == Qt.ItemDataRole.ForegroundRole and row.decision == StagedDecision.SKIP:
            return QColor("#7b8794")
        return None

    def flags(self, index):
        flags = super().flags(index)
        return flags | Qt.ItemFlag.ItemIsEditable if COLUMNS[index.column()] in EDITABLE else flags

    def setData(self, index, value, role=Qt.ItemDataRole.EditRole) -> bool:
        row, column = self.rows[index.row()], COLUMNS[index.column()]
        if role != Qt.ItemDataRole.EditRole or value == self.text(row, column):
            return False
        self.on_edit(row.id, EDITABLE[column], value)
        return True


def has_status(row: StagedTransaction, status: str) -> bool:
    match status:
        case "pending":
            return row.decision == StagedDecision.PENDING
        case "new":
            return row.duplicate_status == DuplicateStatus.NEW
        case "confirmed":
            return row.duplicate_status == DuplicateStatus.CONFIRMED
        case "possible":
            return row.duplicate_status in (DuplicateStatus.POSSIBLE, DuplicateStatus.UPDATE)
        case "problems":
            return bool(row.problems)
        case "unclassified":
            return row.category_id is None
    return True
