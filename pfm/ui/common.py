"""Piezas compartidas por las páginas."""
import logging
import sqlite3
from collections.abc import Callable
from contextlib import contextmanager
from datetime import date, datetime
from decimal import Decimal

from PySide6.QtCore import QLocale, Qt
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QHeaderView, QLabel, QMessageBox, QPushButton, QTableWidget,
                               QTableWidgetItem, QWidget)
from sqlalchemy.exc import SQLAlchemyError

from ..core.errors import AppError
from ..i18n import language, tr
from ..importing.values import parse_amount, parse_date

log = logging.getLogger(__name__)
log_folder = ""  # lo fija el arranque; aparece en el aviso de error inesperado


def label(text: str, name: str = "") -> QLabel:
    widget = QLabel(text)
    widget.setObjectName(name)
    widget.setTextFormat(Qt.TextFormat.PlainText)
    widget.setWordWrap(name != "figure")
    return widget


def button(text: str, action: Callable[[], object], primary: bool = False) -> QPushButton:
    widget = QPushButton(text)
    widget.setProperty("primary", primary)
    widget.clicked.connect(lambda: action())
    return widget


def error_text(error: BaseException) -> str:
    if isinstance(error, AppError):
        return tr(error.key, **error.params)
    if isinstance(error, OSError) and not isinstance(error, (sqlite3.Error, SQLAlchemyError)):
        return tr("error.file", detail=error.strerror or type(error).__name__)
    return tr("error.unexpected", path=log_folder)


def show_error(parent: QWidget | None, error: BaseException) -> None:
    if not isinstance(error, AppError):
        log.error("Error", exc_info=error)
    QMessageBox.warning(parent, tr("common.error"), error_text(error))


def attempt(parent: QWidget, action: Callable[[], object]) -> bool:
    """Ejecuta la acción; si falla, lo explica y devuelve False."""
    try:
        action()
        return True
    except Exception as e:
        show_error(parent, e)
        return False


def format_datetime(when: datetime) -> str:
    return QLocale().toString(when, QLocale.FormatType.ShortFormat)


def format_date(day: date | None) -> str:
    return "" if day is None else day.strftime("%Y-%m-%d" if language() == "zh" else "%d/%m/%Y")


def read_date(text: str) -> date:
    day = parse_date(text, "dmy")
    if day is None:
        raise AppError("error.date_invalid")
    return day


def _decimal() -> str:
    return "," if language() == "es" else "."


def format_amount(value: Decimal | None) -> str:
    """Con al menos dos decimales, sin pasar por coma flotante."""
    if value is None:
        return ""
    value = value.normalize()
    text = f"{value:,.{max(2, -value.as_tuple().exponent)}f}"
    return text.translate(str.maketrans(",.", ".,")) if _decimal() == "," else text


def read_amount(text: str) -> Decimal:
    value = parse_amount(text, _decimal())
    if value is None:
        raise AppError("error.amount_invalid")
    return value


@contextmanager
def busy():
    QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
    try:
        yield
    finally:
        QApplication.restoreOverrideCursor()


def table(headers: list[str]) -> QTableWidget:
    widget = QTableWidget(0, len(headers))
    widget.setHorizontalHeaderLabels(headers)
    widget.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
    widget.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
    widget.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    widget.setAlternatingRowColors(True)
    widget.setShowGrid(False)
    widget.setWordWrap(False)
    widget.verticalHeader().hide()
    widget.verticalHeader().setDefaultSectionSize(36)
    widget.horizontalHeader().setDefaultAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
    widget.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
    return widget


def fill(widget: QTableWidget, rows: list[list[str]]) -> None:
    selected = widget.currentRow()
    widget.setRowCount(len(rows))
    for r, row in enumerate(rows):
        for c, text in enumerate(row):
            item = QTableWidgetItem(text)
            item.setToolTip(text)
            widget.setItem(r, c, item)
    if 0 <= selected < len(rows):
        widget.selectRow(selected)
    else:
        widget.setCurrentItem(None)
