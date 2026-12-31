from datetime import date

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QHBoxLayout, QLineEdit, QMessageBox, QStyledItemDelegate, QVBoxLayout, QWidget

from ..core.enums import BudgetPeriod
from ..core.errors import AppError
from ..finance.budgets import DEFAULT_ALERTS, BudgetState
from ..finance.totals import Basis
from ..i18n import language, tr
from ..services.app import App
from .analysis_tabs import align_numbers, month_name, percent
from .common import attempt, busy, button, fill, format_amount, label, read_amount, table
from .forms import Form, category_options, combo


class BudgetDialog(Form):
    def __init__(self, parent: QWidget, app: App, item: BudgetState | None = None):
        super().__init__(parent, app, tr("budgets.amount"))
        self.category = combo([(tr("budgets.everything"), None), *category_options(app, "expense", item.category_id if item else None)],
                              item.category_id if item else None)
        self.user = combo([(tr("analysis.family"), None), *((u.name, u.id) for u in app.people.users())],
                          item.user_id if item else None)
        self.period = combo([(tr(f"budget_period.{p}"), p) for p in BudgetPeriod], item.period if item else None)
        self.amount = QLineEdit(format_amount(item.amount) if item else "")
        self.alerts = QLineEdit(", ".join(map(str, item.alerts if item else DEFAULT_ALERTS)))
        for widget in (self.category, self.user, self.period):
            widget.setEnabled(item is None)  # para limitar otra cosa se crea otro
        for text, field in (("budgets.what", self.category), ("analysis.scope", self.user), ("common.type", self.period),
                            ("budgets.amount", self.amount), ("budgets.alerts", self.alerts)):
            self.form.addRow(tr(text), field)
        self.add_buttons()

    def save(self) -> None:
        parts = [p.strip() for p in self.alerts.text().replace("，", ",").split(",") if p.strip()]
        if not all(p.isascii() and p.isdecimal() for p in parts):
            raise AppError("error.alerts_invalid")
        self.app.budgets.save(self.category.currentData(), self.user.currentData(), BudgetPeriod(self.period.currentData()),
                              read_amount(self.amount.text()), tuple(map(int, parts)))


class BudgetsPage(QWidget):
    def __init__(self, app: App):
        super().__init__()
        self.app, self.items, self.data = app, [], None
        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 24, 28, 24)
        layout.setSpacing(12)
        layout.addWidget(label(tr("nav.budgets"), "title"))
        layout.addWidget(label(tr("budgets.help"), "help"))
        row, today = QHBoxLayout(), date.today()
        self.edit, self.retire = button(tr("common.edit"), self.on_edit), button(tr("budgets.retire"), self.on_retire)
        self.month = combo([(month_name(m), m) for m in range(1, 13)], today.month)
        self.year = combo([(str(y), y) for y in range(today.year + 1, today.year - 10, -1)], today.year)
        self.basis = combo([(tr(f"basis.{b}"), b) for b in Basis])
        for widget in (button(tr("budgets.add"), lambda: self.open(None), primary=True), self.edit, self.retire):
            row.addWidget(widget)
        row.addStretch()
        for widget in (self.month, self.year, self.basis):
            widget.activated.connect(lambda _: self.show_data())
            row.addWidget(widget)
        layout.addLayout(row)
        self.table = table([tr("budgets.what"), tr("analysis.scope"), tr("common.type"), tr("budgets.amount"), tr("budgets.spent"),
                            tr("budgets.remaining"), tr("budgets.used"), tr("budgets.alert")])
        self.table.setItemDelegateForColumn(6, UsageDelegate(self.table))
        self.table.itemSelectionChanged.connect(self.update_buttons)
        self.table.itemDoubleClicked.connect(lambda _: self.on_edit())
        layout.addWidget(self.table, 1)
        self.note = label("", "help")
        layout.addWidget(self.note)

    def refresh(self) -> None:
        with busy():
            self.data = self.app.finance.snapshot(language())
        self.show_data()

    def show_data(self) -> None:
        data = self.data
        self.items = self.app.budgets.states(data.ledger, self.year.currentData(), self.month.currentData(), data.parents,
                                             Basis(self.basis.currentData()))
        fill(self.table, [[data.full_name(b.category_id) or tr("budgets.everything"), data.users.get(b.user_id, tr("analysis.family")),
                           tr(f"budget_period.{b.period}"), *(format_amount(v) for v in (b.amount, b.spent, b.remaining)),
                           percent(b.used), alert_text(b)] for b in self.items])
        align_numbers(self.table, 3)
        for row, b in enumerate(self.items):
            self.table.item(row, 6).setData(Qt.ItemDataRole.UserRole, (float(b.used), level(b)))
        self.note.setText("" if self.items else tr("budgets.none"))
        self.update_buttons()

    def current(self) -> BudgetState | None:
        rows = self.table.selectionModel().selectedRows()
        return self.items[rows[0].row()] if rows else None

    def update_buttons(self) -> None:
        self.edit.setEnabled(self.current() is not None)
        self.retire.setEnabled(self.current() is not None)

    def open(self, item: BudgetState | None) -> None:
        if BudgetDialog(self, self.app, item).exec():
            self.refresh()

    def on_edit(self) -> None:
        if item := self.current():
            self.open(item)

    def on_retire(self) -> None:
        item = self.current()
        if QMessageBox.question(self, tr("budgets.retire"), tr("budgets.retire_question")) == QMessageBox.StandardButton.Yes:
            attempt(self, lambda: self.app.budgets.retire(item.budget_id))
            self.refresh()


def alert_text(b: BudgetState) -> str:
    if b.remaining < 0:
        return tr("budgets.over")
    return tr("budgets.reached", n=b.alert) if b.alert else ""


def level(b: BudgetState) -> str:
    return "over" if b.remaining < 0 else "near" if b.alert else "ok"


LEVELS = {"ok": "#9fd3cb", "near": "#f3cf7a", "over": "#f0a8a0"}


class UsageDelegate(QStyledItemDelegate):
    """Porcentaje usado sobre una barra. La columna de aviso lo dice también con palabras."""

    def paint(self, painter: QPainter, option, index) -> None:
        used, kind = index.data(Qt.ItemDataRole.UserRole) or (0, "ok")
        area = QRectF(option.rect).adjusted(6, 8, -6, -8)
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#e4e9ef"))
        painter.drawRoundedRect(area, 4, 4)
        painter.setBrush(QColor(LEVELS[kind]))
        painter.drawRoundedRect(QRectF(area.x(), area.y(), area.width() * max(0, min(used, 100)) / 100, area.height()), 4, 4)
        painter.setPen(QColor("#1f2933"))
        painter.drawText(area, Qt.AlignmentFlag.AlignCenter, index.data())
        painter.restore()
