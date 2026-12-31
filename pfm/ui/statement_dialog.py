"""Cuenta y formato de un extracto, con una muestra de cómo se va a leer."""
from dataclasses import replace

from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFormLayout, QGridLayout, QLabel,
                               QSpinBox, QVBoxLayout, QWidget)

from ..i18n import tr
from ..importing import layout as lay
from ..importing.values import DATE_ORDERS, DECIMALS
from ..services.app import App
from ..services.statements import Draft
from .common import fill, format_amount, format_date, label, table

SKIP = 2  # resultado del diálogo, además de aceptar (1) y cancelar (0)


def owners(app: App) -> list[tuple[str, int, int | None]]:
    """Cuentas y tarjetas activas: (texto, cuenta, tarjeta)."""
    result = [(a.name, a.id, None) for a in app.people.accounts(only_active=True)]
    return result + [(f"{c.name} ({c.account.name})", c.account_id, c.id) for c in app.people.cards() if c.active]


class StatementDialog(QDialog):
    def __init__(self, parent: QWidget, app: App, draft: Draft):
        super().__init__(parent)
        self.app, self.draft = app, draft
        self.setWindowTitle(tr("setup.title"))
        self.resize(900, 640)
        self.owners = owners(app)
        layout = QVBoxLayout(self)
        layout.addWidget(label(draft.raw.path.name, "subtitle"))
        layout.addWidget(label(tr("setup.help"), "help"))

        self.owner = QComboBox()
        self.owner.addItem("—")
        self.owner.addItems([text for text, _, _ in self.owners])
        for index, (_, account, card) in enumerate(self.owners, 1):
            if (account, card) == (draft.account_id, draft.card_id):
                self.owner.setCurrentIndex(index)
        self.header = QSpinBox()
        self.header.setRange(0, min(lay.HEADER_ROWS, len(self.sheet.rows)))
        self.header.setValue(draft.layout.header_row + 1)
        form = QFormLayout()
        form.addRow(tr("setup.owner"), self.owner)
        form.addRow(tr("setup.header"), self.header)
        layout.addLayout(form)

        self.columns = {name: QComboBox() for name in lay.FIELDS}
        self.date_order, self.decimal = QComboBox(), QComboBox()
        for order in DATE_ORDERS:
            self.date_order.addItem(tr(f"date_order.{order}"), order)
        for mark, sample in zip(DECIMALS, ("1.234,56", "1,234.56"), strict=True):
            self.decimal.addItem(sample, mark)
        self.invert = QCheckBox(tr("setup.invert"))
        grid = QGridLayout()
        fields = [(tr(f"field.{n}"), c) for n, c in self.columns.items()]
        fields += [(tr("setup.date_order"), self.date_order), (tr("setup.decimal"), self.decimal)]
        for index, (text, combo) in enumerate(fields):
            grid.addWidget(QLabel(text), index // 3, index % 3 * 2)
            grid.addWidget(combo, index // 3, index % 3 * 2 + 1)
        for column in (1, 3, 5):
            grid.setColumnStretch(column, 1)
        layout.addLayout(grid)
        layout.addWidget(self.invert)

        self.warning, self.status = label("", "warning"), label("", "help")
        self.sample = table([tr("review.row"), tr("field.date"), tr("field.concept"), tr("field.amount"),
                             tr("field.balance"), tr("common.status")])
        layout.addWidget(self.warning)
        layout.addWidget(self.sample, 1)
        layout.addWidget(self.status)
        buttons = QDialogButtonBox()
        self.save = buttons.addButton(tr("common.save"), QDialogButtonBox.ButtonRole.AcceptRole)
        self.save.setProperty("primary", True)
        skip = buttons.addButton(tr("setup.skip"), QDialogButtonBox.ButtonRole.ActionRole)
        buttons.addButton(tr("common.cancel"), QDialogButtonBox.ButtonRole.RejectRole)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        skip.clicked.connect(lambda: self.done(SKIP))
        layout.addWidget(buttons)

        self.show_layout()
        self.header.valueChanged.connect(self.on_header)
        self.owner.currentIndexChanged.connect(self.on_owner)
        for combo in self.columns.values():
            combo.activated.connect(self.on_columns)
        for combo in (self.date_order, self.decimal):
            combo.activated.connect(self.on_formats)
        self.invert.clicked.connect(self.on_formats)
        self.on_owner()

    @property
    def sheet(self):
        return self.draft.raw.sheets[self.draft.sheet]

    def show_layout(self) -> None:
        """Pasa el formato del borrador a los campos."""
        current = self.draft.layout
        titles = self.sheet.rows[current.header_row] if current.header_row >= 0 else []
        width = max(map(len, self.sheet.rows[:200]), default=0)
        for name, combo in self.columns.items():
            combo.clear()
            combo.addItem("—", None)
            for n in range(width):
                title = titles[n] if n < len(titles) and titles[n] is not None else tr("setup.column", n=n + 1)
                combo.addItem(str(title), n)
            combo.setCurrentIndex(current.columns.get(name, -1) + 1)
        self.date_order.setCurrentIndex(self.date_order.findData(current.date_order))
        self.decimal.setCurrentIndex(self.decimal.findData(current.decimal))
        self.invert.setChecked(current.invert)

    def guess_formats(self) -> None:
        self.draft.layout, self.draft.ambiguous = lay.guess_formats(self.sheet, self.draft.layout)

    def on_header(self, value: int) -> None:
        columns = lay.guess_columns(self.sheet.rows[value - 1]) if value else {}
        self.draft.layout = replace(self.draft.layout, header_row=value - 1, columns=columns)
        self.guess_formats()
        self.show_layout()
        self.refresh()

    def on_columns(self) -> None:
        self.draft.layout = replace(self.draft.layout, columns={
            n: c.currentData() for n, c in self.columns.items() if c.currentData() is not None})
        self.guess_formats()
        self.show_layout()
        self.refresh()

    def on_formats(self) -> None:
        self.draft.layout = replace(self.draft.layout, date_order=self.date_order.currentData(),
                                    decimal=self.decimal.currentData(), invert=self.invert.isChecked())
        self.refresh()

    def on_owner(self) -> None:
        index = self.owner.currentIndex()
        _, self.draft.account_id, self.draft.card_id = self.owners[index - 1] if index > 0 else ("", None, None)
        if not self.draft.remembered:
            self.draft.layout = replace(self.draft.layout, invert=False)
            self.draft.layout = replace(self.draft.layout, invert=self.app.statements.suggests_invert(self.draft))
            self.invert.setChecked(self.draft.layout.invert)
        self.refresh()

    def refresh(self) -> None:
        notes = []
        if self.app.statements.other_iban(self.draft):
            notes.append(tr("setup.other_iban"))
        if "date_order" in self.draft.ambiguous:
            notes.append(tr("setup.ambiguous_date"))
        if "decimal" in self.draft.ambiguous:
            notes.append(tr("setup.ambiguous_decimal"))
        self.warning.setText("\n".join(notes))
        self.warning.setVisible(bool(notes))
        if not self.draft.layout.complete:
            fill(self.sample, [])
            self.status.setText(tr("setup.incomplete"))
            self.save.setEnabled(False)
            return
        result = self.app.statements.preview(self.draft)
        fill(self.sample, [[r.locator, format_date(r.date), r.concept, format_amount(r.amount), format_amount(r.balance),
                            ", ".join(tr(f"problem.{p}") for p in r.problems) or "✔"] for r in result.rows[:50]])
        ready = self.draft.account_id is not None and bool(result.rows)
        found = tr("setup.found", count=len(result.rows), problems=sum(bool(r.problems) for r in result.rows),
                   ignored=len(result.ignored))
        self.status.setText(found if ready else f"{found} {tr('setup.incomplete')}")
        self.save.setEnabled(ready)
