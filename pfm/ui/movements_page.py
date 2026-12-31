from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox, QHBoxLayout, QHeaderView, QLineEdit, QMenu,
                               QMessageBox, QPushButton, QVBoxLayout, QWidget)

from ..core.enums import TransactionType
from ..core.errors import AppError
from ..db.models import Transaction
from ..i18n import language, tr
from ..services.app import App
from ..services.classification import CLASSIFIABLE
from .classify_dialog import CategoryPicker
from .common import attempt, busy, button, fill, format_amount, format_date, label, show_error, table
from .movement_dialogs import MovementDialog, OwnerDialog


class MovementsPage(QWidget):
    def __init__(self, app: App):
        super().__init__()
        self.app = app
        self.items = []
        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 24, 28, 24)
        layout.addWidget(label(tr("nav.movements"), "title"))
        self.help = label("", "help")
        layout.addWidget(self.help)
        layout.addLayout(self._filters())
        layout.addLayout(self._actions())
        self.table = table([tr("field.date"), tr("field.concept"), tr("field.amount"), tr("field.currency"),
                            tr("review.account"), tr("review.type"), tr("review.category")])
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        for column, width in ((0, 100), (2, 110), (3, 75), (4, 160), (5, 150), (6, 150)):
            self.table.setColumnWidth(column, width)
        self.table.itemSelectionChanged.connect(self.show_sources)
        self.table.itemDoubleClicked.connect(lambda _: self.on_edit())
        layout.addWidget(self.table, 1)
        self.sources = label("", "help")
        layout.addWidget(self.sources)

    def _filters(self) -> QHBoxLayout:
        row = QHBoxLayout()
        self.search, self.year, self.account, self.type = QLineEdit(), QComboBox(), QComboBox(), QComboBox()
        self.search.setPlaceholderText(tr("review.search"))
        self.search.editingFinished.connect(self.show_rows)
        self.type.addItem(tr("review.all"), None)
        for type_ in TransactionType:
            self.type.addItem(tr(f"transaction_type.{type_}"), type_)
        row.addWidget(self.search, 2)
        for combo in (self.year, self.account, self.type):
            combo.setMinimumHeight(32)
            combo.activated.connect(self.show_rows)
            row.addWidget(combo, 1)
        self.voided = QCheckBox(tr("movements.show_voided"))
        self.voided.toggled.connect(lambda _: self.show_rows())
        row.addWidget(self.voided)
        return row

    def _actions(self) -> QHBoxLayout:
        row = QHBoxLayout()
        row.addWidget(button(tr("movements.add"), self.on_add, primary=True))
        self.edit = button(tr("common.edit"), self.on_edit)
        self.recategorize = button(tr("movements.set_category"), self.on_category)
        self.retype, menu = QPushButton(tr("movements.set_type")), QMenu(self)
        for type_ in TransactionType:
            menu.addAction(tr(f"transaction_type.{type_}")).triggered.connect(
                lambda _=False, t=type_: self.change(lambda ids: self.app.movements.set_type(ids, t)))
        self.retype.setMenu(menu)
        self.share = button(tr("movements.set_owner"), self.on_owner)
        self.link = button(tr("movements.link"), self.on_link)
        self.void = button(tr("movements.void"), self.on_void)
        for widget in (self.edit, self.recategorize, self.retype, self.share, self.link, self.void):
            row.addWidget(widget)
        row.addStretch()
        return row

    # --- datos ---------------------------------------------------------------------------
    def refresh(self) -> None:
        options = {self.year: [(str(y), y) for y in self.app.movements.years()],
                   self.account: [(a.name, a.id) for a in self.app.people.accounts()]}
        for combo, items in options.items():
            current = combo.currentData()
            combo.clear()
            combo.addItem(tr("review.all"), None)
            for text, value in items:
                combo.addItem(text, value)
            combo.setCurrentIndex(max(0, combo.findData(current)) if current else 0)
        self.show_rows()

    def show_rows(self) -> None:
        attempt(self, self._show_rows)

    def _show_rows(self) -> None:
        self.items = self.app.movements.search(self.year.currentData(), self.account.currentData(), self.search.text(),
                                               voided=self.voided.isChecked(), type_=self.type.currentData())
        accounts = {a.id: a.name for a in self.app.people.accounts()}
        cards = {c.id: c.name for c in self.app.people.cards()}
        categories = {n.id: n.name for p in self.app.categories.tree(language()) for n in (p, *p.children)}
        self.help.setText(tr("movements.help", count=len(self.items)))
        fill(self.table, [[format_date(t.operation_date), t.original_concept, format_amount(t.amount), t.currency,
                           cards.get(t.card_id) or accounts[t.account_id], tr(f"transaction_type.{t.type}"),
                           "" if t.type not in CLASSIFIABLE else
                           categories.get(t.category_id) or tr(f"classification.{t.classification_status}")] for t in self.items])
        for row in range(len(self.items)):
            self.table.item(row, 2).setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.void.setText(tr("movements.unvoid" if self.voided.isChecked() else "movements.void"))
        self.show_sources()

    def chosen(self) -> list[Transaction]:
        return [self.items[i.row()] for i in self.table.selectionModel().selectedRows()]

    def show_sources(self) -> None:
        rows, active = self.chosen(), not self.voided.isChecked()
        for widget in (self.recategorize, self.retype, self.share):
            widget.setEnabled(bool(rows) and active)
        self.void.setEnabled(bool(rows))
        self.edit.setEnabled(len(rows) == 1 and active)
        self.link.setEnabled(len(rows) == 2 and active)
        files = self.app.movements.sources(rows[0].id) if len(rows) == 1 else []
        text = tr("movements.sources", files="; ".join(f"{n} ({p})" for n, p in files)) if files else ""
        if len(rows) == 1 and rows[0].notes:
            text += f"\n{tr('movement.notes')}: {rows[0].notes}"
        self.sources.setText(text.strip())

    # --- acciones ------------------------------------------------------------------------
    def change(self, action) -> None:
        def run():
            with busy():
                action([t.id for t in self.chosen()])
                self._show_rows()
        attempt(self, run)

    def on_add(self) -> None:
        def check():
            if not self.app.people.accounts(only_active=True):
                raise AppError("import.need_account")
        if attempt(self, check):
            self._open(MovementDialog(self, self.app))

    def on_edit(self) -> None:
        if len(rows := self.chosen()) == 1 and not self.voided.isChecked():
            self._open(MovementDialog(self, self.app, rows[0]))

    def _open(self, dialog) -> None:
        if dialog.exec():
            attempt(self, self.app.recurring.sync)
            self.refresh()

    def on_owner(self) -> None:
        self._open(OwnerDialog(self, self.app, self.chosen()))

    def on_link(self) -> None:
        self.change(lambda ids: self.app.links.link(*ids))

    def on_void(self) -> None:
        if self.voided.isChecked():
            self.change(self.app.movements.unvoid)
            return
        question = tr("movements.void_question", count=len(self.chosen()))
        if QMessageBox.question(self, tr("movements.void"), question) == QMessageBox.StandardButton.Yes:
            self.change(self.app.movements.void)

    def on_category(self) -> None:
        chosen = self.chosen()
        kinds = {"income" if t.type == TransactionType.INCOME else "expense" for t in chosen}
        if len(kinds) != 1:
            show_error(self, AppError("classify.same_kind"))
            return
        concepts = list(dict.fromkeys(t.original_concept for t in chosen))
        dialog = CategoryPicker(self, self.app, kinds.pop(), concepts, chosen[0].category_id)
        if dialog.exec():
            self.change(lambda ids: self.app.classification.assign(
                Transaction, ids, dialog.category.value(), dialog.remember.isChecked()))
