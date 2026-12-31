from PySide6.QtCore import Qt
from PySide6.QtWidgets import QAbstractItemView, QComboBox, QHBoxLayout, QHeaderView, QLineEdit, QVBoxLayout, QWidget

from ..core.errors import AppError
from ..db.models import Transaction
from ..i18n import language, tr
from ..services.app import App
from .classify_dialog import CategoryPicker
from .common import attempt, button, fill, format_amount, format_date, label, show_error, table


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
        row = QHBoxLayout()
        self.search, self.year, self.account = QLineEdit(), QComboBox(), QComboBox()
        self.search.setPlaceholderText(tr("review.search"))
        self.search.editingFinished.connect(self.show_rows)
        row.addWidget(self.search, 2)
        for combo in (self.year, self.account):
            combo.setMinimumHeight(32)
            combo.activated.connect(self.show_rows)
            row.addWidget(combo, 1)
        self.recategorize = button(tr("movements.set_category"), self.on_category)
        row.addWidget(self.recategorize)
        layout.addLayout(row)
        self.table = table([tr("field.date"), tr("field.concept"), tr("field.amount"), tr("field.currency"),
                            tr("review.account"), tr("review.type"), tr("review.category")])
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        for column, width in ((0, 100), (2, 110), (3, 75), (4, 160), (5, 150), (6, 150)):
            self.table.setColumnWidth(column, width)
        self.table.itemSelectionChanged.connect(self.show_sources)
        layout.addWidget(self.table, 1)
        self.sources = label("", "help")
        layout.addWidget(self.sources)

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
        self.items = self.app.movements.search(self.year.currentData(), self.account.currentData(), self.search.text())
        accounts = {a.id: a.name for a in self.app.people.accounts()}
        cards = {c.id: c.name for c in self.app.people.cards()}
        categories = {n.id: n.name for p in self.app.categories.tree(language()) for n in (p, *p.children)}
        self.help.setText(tr("movements.help", count=len(self.items)))
        fill(self.table, [[format_date(t.operation_date), t.original_concept, format_amount(t.amount), t.currency,
                           cards.get(t.card_id) or accounts[t.account_id], tr(f"transaction_type.{t.type}"),
                           categories.get(t.category_id) or tr(f"classification.{t.classification_status}")] for t in self.items])
        for row in range(len(self.items)):
            self.table.item(row, 2).setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.show_sources()

    def show_sources(self) -> None:
        rows = self.table.selectionModel().selectedRows()
        self.recategorize.setEnabled(bool(rows))
        files = self.app.movements.sources(self.items[rows[0].row()].id) if len(rows) == 1 else []
        self.sources.setText(tr("movements.sources", files="; ".join(f"{n} ({p})" for n, p in files)) if files else "")

    def on_category(self) -> None:
        chosen = [self.items[i.row()] for i in self.table.selectionModel().selectedRows()]
        kinds = {"income" if t.type == "income" else "expense" for t in chosen}
        if len(kinds) != 1:
            show_error(self, AppError("classify.same_kind"))
            return
        concepts = list(dict.fromkeys(t.original_concept for t in chosen))
        dialog = CategoryPicker(self, self.app, kinds.pop(), concepts, chosen[0].category_id)
        if dialog.exec() and attempt(self, lambda: self.app.classification.assign(
                Transaction, [t.id for t in chosen], dialog.category.value(), dialog.remember.isChecked())):
            self.show_rows()
