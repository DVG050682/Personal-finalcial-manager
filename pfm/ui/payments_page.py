"""Calendario de pagos y gastos recurrentes."""
from PySide6.QtWidgets import QCheckBox, QHBoxLayout, QLineEdit, QMessageBox, QSpinBox, QTabWidget, QVBoxLayout, QWidget

from ..core.currencies import CURRENCIES
from ..core.enums import FrequencyUnit
from ..db.models import RecurringExpense
from ..i18n import language, tr
from ..services.app import App
from ..services.recurring import RecurringData
from .calendar_tab import CalendarTab
from .common import attempt, button, fill, format_amount, format_date, label, read_amount, table
from .forms import CategoryBox, Form, OwnerBox, combo, date_field, picked

_KNOWN = {("week", 1), ("month", 1), ("month", 2), ("month", 3), ("month", 6), ("year", 1)}


def rhythm(unit: str, interval: int) -> str:
    if (unit, interval) in _KNOWN:
        return tr(f"rhythm.{unit}_{interval}")
    return tr("rhythm.other", n=interval, unit=tr(f"frequency.{unit}"))


class RecurringDialog(Form):
    def __init__(self, parent: QWidget, app: App, item: RecurringExpense | RecurringData | None = None):
        super().__init__(parent, app, tr("nav.payments"))
        saved = item if isinstance(item, RecurringExpense) else None
        self.recurring_id = saved.id if saved else None
        self.merchant_id = item.merchant_id if item else None
        data = item if isinstance(item, RecurringData) else None
        self.concept = QLineEdit(item.concept if item else "")
        self.concept.setMaxLength(200)
        self.amount = QLineEdit(format_amount(item.amount) if item else "")
        self.currency = combo([(c, c) for c in CURRENCIES], item.currency if item else app.settings.get("currency"))
        self.estimate = QCheckBox(tr("recurring.estimate"))
        self.estimate.setChecked(bool(saved.amount_is_estimate if saved else data and data.estimate))
        self.interval = QSpinBox()
        self.interval.setRange(1, 60)
        self.interval.setMinimumHeight(32)
        self.interval.setValue(saved.frequency_interval if saved else data.interval if data else 1)
        self.unit = combo([(tr(f"frequency.{u}"), u) for u in FrequencyUnit],
                          saved.frequency_unit if saved else data.unit if data else FrequencyUnit.MONTH)
        every = QHBoxLayout()
        every.addWidget(self.interval)
        every.addWidget(self.unit, 1)
        self.first = date_field(saved.first_payment_date if saved else data.first if data else None)
        end = saved.end_date if saved else None
        self.has_end, self.end = QCheckBox(tr("recurring.has_end")), date_field(end)
        self.prorate = QCheckBox(tr("recurring.prorate"))
        self.prorate.setChecked(bool(saved and saved.prorate or data and data.prorate))
        self.category = CategoryBox(app, "expense", item.category_id if item else None, optional=True)
        self.account = combo([(tr("recurring.any_account"), None), *((a.name, a.id) for a in app.people.accounts())],
                             item.account_id if item else None)
        self.owner = OwnerBox(app, item.ownership, item.user_id) if item else OwnerBox(app)
        self.owner.kind.removeItem(self.owner.kind.findData("shared"))  # el reparto por porcentajes, en cada movimiento
        for text, field in (("field.concept", self.concept), ("field.amount", self.amount), ("common.currency", self.currency),
                            (None, self.estimate), ("recurring.every", every), ("recurring.first", self.first),
                            (None, self.has_end), ("recurring.end", self.end), (None, self.prorate),
                            ("review.category", self.category), ("review.account", self.account), ("movement.owner", self.owner)):
            self.form.addRow(tr(text) if text else "", field)
        self.has_end.toggled.connect(lambda on: self.form.setRowVisible(self.end, on))
        self.has_end.setChecked(end is not None)
        self.form.setRowVisible(self.end, end is not None)
        self.add_buttons()

    def save(self) -> None:
        ownership, user, _ = self.owner.value()
        self.app.recurring.save(RecurringData(
            self.concept.text(), read_amount(self.amount.text()), self.currency.currentData(),
            FrequencyUnit(self.unit.currentData()), picked(self.first), self.interval.value(),
            picked(self.end) if self.has_end.isChecked() else None, self.estimate.isChecked(), self.prorate.isChecked(),
            self.category.value(), self.merchant_id, self.account.currentData(), ownership, user), self.recurring_id)


class RecurringTab(QWidget):
    def __init__(self, app: App):
        super().__init__()
        self.app, self.items = app, []
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 12, 0, 0)
        layout.setSpacing(12)
        layout.addWidget(label(tr("recurring.help"), "help"))
        row = QHBoxLayout()
        self.edit = button(tr("common.edit"), self.on_edit)
        self.toggle = button(tr("common.deactivate"), self.on_toggle)
        for widget in (button(tr("recurring.add"), lambda: self.open(None), primary=True), self.edit, self.toggle,
                       button(tr("recurring.find"), self.on_find)):
            row.addWidget(widget)
        row.addStretch()
        layout.addLayout(row)
        self.table = table([tr("field.concept"), tr("field.amount"), tr("recurring.frequency"), tr("review.category"),
                            tr("recurring.first"), tr("recurring.end"), tr("common.status")])
        self.table.itemSelectionChanged.connect(self.update_buttons)
        self.table.itemDoubleClicked.connect(lambda _: self.on_edit())
        layout.addWidget(self.table, 1)

    def refresh(self) -> None:
        names = {n.id: n.name for p in self.app.categories.tree(language()) for n in (p, *p.children)}
        self.items = self.app.recurring.list()
        fill(self.table, [[r.concept, f"{'≈ ' if r.amount_is_estimate else ''}{format_amount(r.amount)} {r.currency}",
                           rhythm(r.frequency_unit, r.frequency_interval), names.get(r.category_id, ""),
                           format_date(r.first_payment_date), format_date(r.end_date),
                           tr("common.active" if r.active else "common.inactive")] for r in self.items])
        self.update_buttons()

    def current(self) -> RecurringExpense | None:
        rows = self.table.selectionModel().selectedRows()
        return self.items[rows[0].row()] if rows else None

    def update_buttons(self) -> None:
        item = self.current()
        self.edit.setEnabled(item is not None)
        self.toggle.setEnabled(item is not None)
        self.toggle.setText(tr("common.deactivate" if item is None or item.active else "common.activate"))

    def open(self, item) -> bool:
        done = bool(RecurringDialog(self, self.app, item).exec())
        self.refresh()
        return done

    def on_edit(self) -> None:
        if item := self.current():
            self.open(item)

    def on_toggle(self) -> None:
        item = self.current()
        attempt(self, lambda: self.app.recurring.set_active(item.id, not item.active))
        self.refresh()

    def on_find(self) -> None:
        """Propone uno a uno los pagos que se repiten. Añadirlo o no es decisión del usuario."""
        found = self.app.recurring.suggestions()
        if not found:
            QMessageBox.information(self, tr("recurring.find"), tr("recurring.none_found"))
        for x in found:
            text = tr("recurring.found", concept=x.concept, count=x.count, frequency=rhythm(x.unit, x.interval),
                      amount=f"{format_amount(x.amount)} {x.last.currency}")
            buttons = QMessageBox.StandardButton
            answer = QMessageBox.question(self, tr("recurring.find"), text, buttons.Yes | buttons.No | buttons.Cancel)
            if answer == buttons.Cancel:
                break
            if answer == buttons.Yes:
                self.open(RecurringData(x.last.key.title(), x.amount, x.last.currency, x.unit, x.last.day, x.interval,
                                        estimate=x.estimate, prorate=x.unit == "year", category_id=x.last.category_id,
                                        merchant_id=x.last.merchant_id, account_id=x.last.account_id))


class PaymentsPage(QWidget):
    def __init__(self, app: App):
        super().__init__()
        self.app = app
        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 24, 28, 24)
        layout.addWidget(label(tr("nav.payments"), "title"))
        self.tabs, self.calendar, self.recurring = QTabWidget(), CalendarTab(app), RecurringTab(app)
        self.tabs.addTab(self.calendar, tr("payments.tab_calendar"))
        self.tabs.addTab(self.recurring, tr("payments.tab_recurring"))
        self.tabs.currentChanged.connect(lambda _: self.refresh())
        layout.addWidget(self.tabs)

    def refresh(self) -> None:
        attempt(self, self.app.recurring.sync)
        self.tabs.currentWidget().refresh()
