from decimal import Decimal

from PySide6.QtWidgets import QDialog, QFormLayout, QHBoxLayout, QLineEdit, QVBoxLayout, QWidget

from ..core.currencies import CURRENCIES
from ..core.errors import AppError
from ..i18n import tr
from ..services.app import App
from .common import attempt, button, fill, format_date, label, table
from .forms import combo, date_field, picked


class RatesDialog(QDialog):
    def __init__(self, parent: QWidget, app: App):
        super().__init__(parent)
        self.app, self.items = app, []
        self.setWindowTitle(tr("rates.title"))
        self.setMinimumSize(560, 460)
        main = app.settings.get("currency")
        layout = QVBoxLayout(self)
        layout.addWidget(label(tr("rates.help"), "help"))
        form = QFormLayout()
        self.day = date_field()
        self.base = combo([(c, c) for c in CURRENCIES if c != main])
        self.rate = QLineEdit()
        form.addRow(tr("movement.date"), self.day)
        form.addRow(tr("common.currency"), self.base)
        form.addRow(tr("rates.value", currency=main), self.rate)
        layout.addLayout(form)
        self.table = table([tr("movement.date"), tr("common.currency"), tr("rates.title")])
        row = QHBoxLayout()
        row.addWidget(button(tr("common.add"), self.on_add, primary=True))
        row.addWidget(button(tr("rates.delete"), self.on_delete))
        row.addStretch()
        row.addWidget(button(tr("common.close"), self.accept))
        layout.addWidget(self.table, 1)
        layout.addLayout(row)
        self.refresh()

    def refresh(self) -> None:
        self.items = self.app.rates.list()
        fill(self.table, [[format_date(r.day), r.base, f"{r.rate.normalize():f} {r.quote}"] for r in self.items])

    def on_add(self) -> None:
        def save():
            text = self.rate.text().strip().replace(",", ".")
            if not text.replace(".", "", 1).isdecimal() or not text.isascii():
                raise AppError("error.amount_invalid")
            self.app.rates.save(picked(self.day), self.base.currentData(), Decimal(text))
            self.refresh()
        attempt(self, save)

    def on_delete(self) -> None:
        if rows := self.table.selectionModel().selectedRows():
            r = self.items[rows[0].row()]
            attempt(self, lambda: self.app.rates.delete(r.day, r.base, r.quote))
            self.refresh()
