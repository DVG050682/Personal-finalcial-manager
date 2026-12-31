"""Calendario de pagos previstos."""
from datetime import date

from PySide6.QtGui import QColor
from PySide6.QtWidgets import QCheckBox, QHBoxLayout, QLineEdit, QVBoxLayout, QWidget

from ..core.currencies import CURRENCIES
from ..core.errors import AppError
from ..db.models import ScheduledPayment
from ..i18n import language, tr
from ..services.app import App
from ..services.calendar import OPEN, PaymentState, state
from .common import attempt, button, fill, format_amount, format_date, label, read_amount, table
from .forms import CategoryBox, Form, combo, date_field, picked


class PaymentDialog(Form):
    """Un pago suelto, o el importe de uno previsto."""

    def __init__(self, parent: QWidget, app: App, item: ScheduledPayment | None = None):
        super().__init__(parent, app, tr("calendar.add"))
        self.item = item
        self.concept = QLineEdit(item.concept if item else "")
        self.day = date_field(item.due_date if item else None)
        self.day.setEnabled(not (item and item.recurring_id))
        self.amount = QLineEdit(format_amount(item.expected_amount) if item else "")
        self.currency = combo([(c, c) for c in CURRENCIES], item.currency if item else app.settings.get("currency"))
        self.category = CategoryBox(app, "expense", item.category_id if item else None, optional=True)
        self.account = combo([(tr("recurring.any_account"), None), *((a.name, a.id) for a in app.people.accounts())],
                             item.account_id if item else None)
        for text, field in (("field.concept", self.concept), ("calendar.due", self.day), ("calendar.expected", self.amount),
                            ("common.currency", self.currency), ("review.category", self.category), ("review.account", self.account)):
            self.form.addRow(tr(text), field)
        self.add_buttons()

    def save(self) -> None:
        item = self.item
        self.app.calendar.save(self.concept.text(), picked(self.day), read_amount(self.amount.text()), self.currency.currentData(),
                               self.category.value(), self.account.currentData(),
                               (item.period_start, item.period_end) if item and item.period_start else None, item.id if item else None)


class PaidDialog(Form):
    """Con qué movimiento se pagó. Si no está importado, se crea uno."""

    def __init__(self, parent: QWidget, app: App, item: ScheduledPayment):
        super().__init__(parent, app, tr("calendar.pay"))
        self.setMinimumWidth(620)
        self.item, self.options = item, app.recurring.options(item.id)
        self.form.addRow(label(f"{item.concept} · {format_date(item.due_date)} · {format_amount(item.expected_amount)} {item.currency}",
                               "subtitle"))
        self.how = combo([(f"{tr('calendar.link')}: {format_date(t.operation_date)} · {t.original_concept} · {format_amount(t.amount)}", t.id)
                          for t in self.options] + [(tr("calendar.create"), None)])
        self.day = date_field(min(item.due_date, date.today()))
        self.amount = QLineEdit(format_amount(item.expected_amount))
        accounts = [a for a in app.people.accounts(only_active=True) if a.currency == item.currency]
        self.account = combo([(a.name, a.id) for a in accounts],
                             item.account_id if item.account_id in {a.id for a in accounts} else None)
        self.form.addRow(tr("calendar.which"), self.how)
        self.fields = ((tr("movement.date"), self.day), (tr("field.amount"), self.amount), (tr("review.account"), self.account))
        for text, field in self.fields:
            self.form.addRow(text, field)
        self.how.currentIndexChanged.connect(self._show)
        self._show()
        self.add_buttons()

    def _show(self) -> None:
        for _, field in self.fields:
            self.form.setRowVisible(field, self.how.currentData() is None)

    def save(self) -> None:
        if chosen := self.how.currentData():
            self.app.recurring.pay(self.item.id, chosen)
            return
        if self.account.currentData() is None:
            raise AppError("import.need_account")
        self.app.calendar.pay_by_hand(self.item.id, picked(self.day), read_amount(self.amount.text()), self.account.currentData())


class CalendarTab(QWidget):
    def __init__(self, app: App):
        super().__init__()
        self.app, self.items = app, []
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 12, 0, 0)
        layout.setSpacing(12)
        layout.addWidget(label(tr("calendar.help"), "help"))
        row = QHBoxLayout()
        self.pay = button(tr("calendar.pay"), lambda: self.open(PaidDialog(self, self.app, self.current())))
        self.edit = button(tr("common.edit"), lambda: self.open(PaymentDialog(self, self.app, self.current())))
        self.toggle = button(tr("calendar.cancel"), self.on_toggle)
        for widget in (button(tr("calendar.add"), lambda: self.open(PaymentDialog(self, self.app)), primary=True), self.pay, self.edit,
                       self.toggle):
            row.addWidget(widget)
        row.addStretch()
        self.days = combo([*((tr("calendar.days", n=n), n) for n in (30, 60, 90)), (tr("calendar.all"), None)], 90)
        self.days.activated.connect(lambda _: self.refresh())
        self.closed = QCheckBox(tr("calendar.closed"))
        self.closed.toggled.connect(lambda _: self.refresh())
        row.addWidget(self.closed)
        row.addWidget(self.days)
        layout.addLayout(row)
        self.table = table([tr("calendar.due"), tr("field.concept"), tr("calendar.expected"), tr("review.category"),
                            tr("review.account"), tr("common.status")])
        self.table.itemSelectionChanged.connect(self.update_buttons)
        layout.addWidget(self.table, 1)
        self.sums = label("", "help")
        layout.addWidget(self.sums)

    def refresh(self) -> None:
        names = {n.id: n.name for p in self.app.categories.tree(language()) for n in (p, *p.children)}
        accounts = {a.id: a.name for a in self.app.people.accounts()}
        today = date.today()
        self.items = self.app.calendar.list(self.days.currentData(), self.closed.isChecked())
        states = [state(p, today) for p in self.items]
        fill(self.table, [[format_date(p.due_date), p.concept, f"{format_amount(p.expected_amount)} {p.currency}",
                           names.get(p.category_id, ""), accounts.get(p.account_id, ""), tr(f"payment_state.{s}")]
                          for p, s in zip(self.items, states)])
        for row, s in enumerate(states):
            if s == PaymentState.OVERDUE:
                self.table.item(row, 5).setForeground(QColor("#b42318"))
        parts = [tr("calendar.sum", n=n, amount=" + ".join(f"{format_amount(v)} {c}" for c, v in sums.items()) or "0")
                 for n, sums in self.app.calendar.expected().items()]
        self.sums.setText(tr("calendar.sums", parts="; ".join(parts)))
        self.update_buttons()

    def current(self) -> ScheduledPayment | None:
        rows = self.table.selectionModel().selectedRows()
        return self.items[rows[0].row()] if rows else None

    def update_buttons(self) -> None:
        item = self.current()
        is_open = item is not None and item.status in OPEN
        self.pay.setEnabled(is_open)
        self.edit.setEnabled(is_open)
        self.toggle.setEnabled(item is not None)
        self.toggle.setText(tr("calendar.cancel" if item is None or is_open else "calendar.reopen"))

    def open(self, dialog: Form) -> None:
        if dialog.exec():
            self.refresh()

    def on_toggle(self) -> None:
        item, calendar = self.current(), self.app.calendar
        attempt(self, lambda: calendar.unpay(item.id) if item.transaction_id else calendar.set_cancelled(item.id, item.status in OPEN))
        self.refresh()
