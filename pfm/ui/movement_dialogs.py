"""Formularios de un movimiento y del reparto de varios."""
from PySide6.QtWidgets import QCheckBox, QHBoxLayout, QLabel, QLineEdit, QWidget

from ..core.enums import Origin, TransactionType
from ..db.models import Transaction
from ..i18n import tr
from ..services.app import App
from ..services.movements import MovementData
from .common import format_amount, format_date, label, read_amount
from .forms import CategoryBox, Form, OwnerBox, combo, date_field, picked
from .statement_dialog import owners

_IN, _OUT = (TransactionType.INCOME, TransactionType.REFUND), (TransactionType.EXPENSE,)


class MovementDialog(Form):
    def __init__(self, parent: QWidget, app: App, item: Transaction | None = None):
        super().__init__(parent, app, tr("movement.title"))
        self.item = item
        self.imported = item is not None and item.origin == Origin.IMPORTED
        self.type = combo([(tr(f"transaction_type.{t}"), t) for t in TransactionType], item.type if item else None)
        self._facts()
        self.form.addRow(tr("common.type"), self.type)
        if not self.imported:
            self.sign = combo([(tr("movement.out"), -1), (tr("movement.in"), 1)], 1 if item and item.amount > 0 else -1)
            self.form.addRow(tr("movement.sign"), self.sign)
        self.category = CategoryBox(app, None, item.category_id if item else None, optional=True)
        self.owner = OwnerBox(app, item.ownership, item.user_id, {x.user_id: x.percent for x in item.shares}) if item else OwnerBox(app)
        self.spread = QCheckBox(tr("movement.period"))
        self.start = date_field(item.accrual_start if item else None)
        self.end = date_field(item.accrual_end if item else None)
        self.period = QWidget()
        row = QHBoxLayout(self.period)
        row.setContentsMargins(0, 0, 0, 0)
        for widget in (QLabel(tr("movement.from")), self.start, QLabel(tr("movement.to")), self.end):
            row.addWidget(widget)
        self.notes = QLineEdit(item.notes or "" if item else "")
        self.form.addRow(tr("review.category"), self.category)
        self.form.addRow(tr("movement.owner"), self.owner)
        self.form.addRow("", self.spread)
        self.form.addRow("", self.period)
        self.form.addRow("", label(tr("movement.period_help"), "help"))
        self.form.addRow(tr("movement.notes"), self.notes)
        self.spread.toggled.connect(lambda on: self.form.setRowVisible(self.period, on))
        self.spread.setChecked(bool(item and item.accrual_start))
        self.form.setRowVisible(self.period, self.spread.isChecked())
        self.type.currentIndexChanged.connect(self._on_type)
        self._on_type()
        self.add_buttons()

    def _facts(self) -> None:
        item = self.item
        if self.imported:
            self.form.addRow(tr("movement.date"), QLabel(format_date(item.operation_date)))
            self.form.addRow(tr("field.concept"), label(item.original_concept))
            self.form.addRow(tr("field.amount"), QLabel(f"{format_amount(item.amount)} {item.currency}"))
            return
        self.day = date_field(item.operation_date if item else None)
        self.concept = QLineEdit(item.original_concept if item else "")
        self.concept.setMaxLength(500)
        self.amount = QLineEdit(format_amount(abs(item.amount)) if item else "")
        self.account = combo([(text, (account, card)) for text, account, card in owners(self.app)],
                             (item.account_id, item.card_id) if item else None)
        self.form.addRow(tr("movement.date"), self.day)
        self.form.addRow(tr("field.concept"), self.concept)
        self.form.addRow(tr("field.amount"), self.amount)
        self.form.addRow(tr("movement.account"), self.account)

    def _on_type(self) -> None:
        """El tipo casi siempre fija el sentido; solo se pregunta en los demás casos."""
        type_ = self.type.currentData()
        if not self.imported:
            fixed = type_ in _IN or type_ in _OUT
            if fixed:
                self.sign.setCurrentIndex(self.sign.findData(1 if type_ in _IN else -1))
            self.form.setRowVisible(self.sign, not fixed)
        kind = None if type_ not in (*_IN, *_OUT) else "income" if type_ == TransactionType.INCOME else "expense"
        if kind != self.category.kind:
            self.category.kind = kind
            self.category.load(self.category.currentData())
            self.category.setCurrentIndex(max(0, self.category.currentIndex()))

    def save(self) -> None:
        item = self.item
        if self.imported:
            facts = (item.operation_date, item.original_concept, item.amount, item.account_id)
            card = item.card_id
        else:
            account, card = self.account.currentData()
            amount = abs(read_amount(self.amount.text())) * self.sign.currentData()
            facts = (picked(self.day), self.concept.text(), amount, account)
        ownership, user, shares = self.owner.value()
        self.app.movements.save(MovementData(
            *facts, TransactionType(self.type.currentData()), self.category.value(), card, ownership, user, shares,
            (picked(self.start), picked(self.end)) if self.spread.isChecked() else None, self.notes.text()),
            item.id if item else None)


class OwnerDialog(Form):
    def __init__(self, parent: QWidget, app: App, items: list[Transaction]):
        super().__init__(parent, app, tr("movement.owner"))
        self.ids = [t.id for t in items]
        first = items[0]
        self.owner = OwnerBox(app, first.ownership, first.user_id, {x.user_id: x.percent for x in first.shares})
        self.form.addRow(tr("movement.owner"), self.owner)
        self.add_buttons()

    def save(self) -> None:
        self.app.movements.set_owner(self.ids, *self.owner.value())
