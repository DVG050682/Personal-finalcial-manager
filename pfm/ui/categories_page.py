"""Categorías, reglas y establecimientos."""
from collections.abc import Callable

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QHBoxLayout, QHeaderView, QLineEdit, QTabWidget, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget

from ..core.enums import RuleMatch
from ..i18n import language, tr
from ..services.app import App
from ..services.categories import CategoryNode
from .category_dialogs import CategoryDialog, MerchantDialog, RuleDialog
from .common import attempt, button, fill, label, table


class CategoriesPage(QWidget):
    def __init__(self, app: App):
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 24, 28, 24)
        layout.addWidget(label(tr("nav.categories"), "title"))
        self.tabs = QTabWidget()
        self.categories, self.rules, self.merchants = CategoriesTab(app), RulesTab(app), MerchantsTab(app)
        for name, tab in (("nav.categories", self.categories), ("categories.tab_rules", self.rules),
                          ("categories.tab_merchants", self.merchants)):
            self.tabs.addTab(tab, tr(name))
        self.tabs.currentChanged.connect(lambda _: self.refresh())
        layout.addWidget(self.tabs)
        self.tree = self.categories.tree

    def refresh(self) -> None:
        self.tabs.currentWidget().refresh()


class CategoriesTab(QWidget):
    def __init__(self, app: App):
        super().__init__()
        self.app = app
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 12, 0, 0)
        layout.addWidget(label(tr("categories.help"), "help"))
        row = QHBoxLayout()
        self.child = button(tr("categories.add_child"), self.on_child)
        self.edit, self.toggle = button(tr("common.edit"), self.on_edit), button(tr("common.deactivate"), self.on_toggle)
        for widget in (button(tr("categories.add"), lambda: self.open(CategoryDialog(self, self.app)), primary=True),
                       self.child, self.edit, self.toggle):
            row.addWidget(widget)
        row.addStretch()
        layout.addLayout(row)
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels([tr("common.name"), tr("common.type"), tr("common.status")])
        self.tree.header().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.tree.itemSelectionChanged.connect(self.update_buttons)
        self.tree.itemDoubleClicked.connect(lambda *_: self.on_edit())
        layout.addWidget(self.tree)

    def refresh(self) -> None:
        current, position = self.current(), self.tree.verticalScrollBar().value()
        self.tree.clear()
        for category in self.app.categories.tree(language()):
            parent = self._item(self.tree, category)
            for child in category.children:
                self._item(parent, child)
        self.tree.expandAll()
        self.tree.verticalScrollBar().setValue(position)
        for item in self.tree.findItems("", Qt.MatchFlag.MatchContains | Qt.MatchFlag.MatchRecursive):
            if current and item.data(0, Qt.ItemDataRole.UserRole).id == current.id:
                self.tree.setCurrentItem(item)
        self.update_buttons()

    @staticmethod
    def _item(parent, node: CategoryNode) -> QTreeWidgetItem:
        item = QTreeWidgetItem(parent, [node.name, tr(f"category_kind.{node.kind}"),
                                        tr("common.active" if node.active else "common.inactive")])
        item.setData(0, Qt.ItemDataRole.UserRole, node)
        return item

    def current(self) -> CategoryNode | None:
        items = self.tree.selectedItems()
        return items[0].data(0, Qt.ItemDataRole.UserRole) if items else None

    def update_buttons(self) -> None:
        node = self.current()
        self.edit.setEnabled(node is not None)
        self.toggle.setEnabled(node is not None)
        self.child.setEnabled(node is not None and self.tree.selectedItems()[0].parent() is None and node.active)
        self.toggle.setText(tr("common.deactivate" if node is None or node.active else "common.activate"))

    def open(self, dialog: CategoryDialog) -> None:
        if dialog.exec():
            self.refresh()

    def on_child(self) -> None:
        node = self.current()
        self.open(CategoryDialog(self, self.app, kind=node.kind, parent_id=node.id))

    def on_edit(self) -> None:
        if node := self.current():
            self.open(CategoryDialog(self, self.app, node))

    def on_toggle(self) -> None:
        node = self.current()
        if attempt(self, lambda: self.app.categories.set_active(node.id, not node.active)):
            self.refresh()


class _SearchTab(QWidget):
    """Tabla con buscador, para listas largas."""

    def __init__(self, app: App, help_text: str, headers: list[str], add: Callable[[], object], edit: Callable[[], object]):
        super().__init__()
        self.app, self.items = app, []
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 12, 0, 0)
        layout.addWidget(label(help_text, "help"))
        self.row = QHBoxLayout()
        self.edit = button(tr("common.edit"), edit)
        self.row.addWidget(button(tr("common.add"), add, primary=True))
        self.row.addWidget(self.edit)
        self.search = QLineEdit()
        self.search.setPlaceholderText(tr("review.search"))
        self.search.textChanged.connect(lambda _: self.refresh())
        self.row.addWidget(self.search, 1)
        layout.addLayout(self.row)
        self.table = table(headers)
        self.table.itemSelectionChanged.connect(self.update_buttons)
        self.table.itemDoubleClicked.connect(lambda _: edit())
        layout.addWidget(self.table)

    def names(self) -> dict[int, str]:
        return {n.id: n.name for p in self.app.categories.tree(language()) for n in (p, *p.children)}

    def show_rows(self, rows: list[tuple[object, list[str]]]) -> None:
        wanted = self.search.text().casefold().strip()
        rows = [(item, cells) for item, cells in rows if wanted in " ".join(cells).casefold()]
        self.items = [item for item, _ in rows]
        fill(self.table, [cells for _, cells in rows])
        self.update_buttons()

    def current(self):
        rows = self.table.selectionModel().selectedRows()
        return self.items[rows[0].row()] if rows else None

    def update_buttons(self) -> None:
        self.edit.setEnabled(self.current() is not None)

    def open(self, dialog) -> None:
        if dialog.exec():
            self.refresh()


class RulesTab(_SearchTab):
    def __init__(self, app: App):
        self.toggle = button(tr("common.deactivate"), self.on_toggle)
        super().__init__(app, tr("rules.help"), [tr("rules.match"), tr("rules.pattern"), tr("review.category"),
                                                 tr("rules.account"), tr("rules.origin"), tr("common.status")],
                         lambda: self.open(RuleDialog(self, app)), self.on_edit)
        self.row.insertWidget(2, self.toggle)

    def refresh(self) -> None:
        names, service = self.names(), self.app.classification
        accounts = {a.id: a.name for a in self.app.people.accounts()}
        merchants = {m.id: m.name for m in service.merchants()}
        self.show_rows([(r, [tr(f"rule_match.{r.match}"),
                             merchants[r.match_merchant_id] if r.match == RuleMatch.MERCHANT else r.pattern,
                             names[r.category_id], accounts.get(r.account_id, tr("common.all")),
                             tr(f"rule_origin.{r.origin}"), tr("common.active" if r.active else "common.inactive")])
                        for r in service.rules()])

    def update_buttons(self) -> None:
        super().update_buttons()
        rule = self.current()
        self.toggle.setEnabled(rule is not None)
        self.toggle.setText(tr("common.deactivate" if rule is None or rule.active else "common.activate"))

    def on_edit(self) -> None:
        if rule := self.current():
            self.open(RuleDialog(self, self.app, rule))

    def on_toggle(self) -> None:
        rule = self.current()
        if attempt(self, lambda: self.app.classification.set_rule_active(rule.id, not rule.active)):
            self.refresh()


class MerchantsTab(_SearchTab):
    def __init__(self, app: App):
        super().__init__(app, tr("merchants.help"), [tr("common.name"), tr("merchants.aliases"), tr("merchants.category")],
                         lambda: self.open(MerchantDialog(self, app)), self.on_edit)

    def refresh(self) -> None:
        names = self.names()
        self.show_rows([(m, [m.name, ", ".join(sorted(a.normalized_concept for a in m.aliases)),
                             names.get(m.default_category_id, "")]) for m in self.app.classification.merchants()])

    def on_edit(self) -> None:
        if merchant := self.current():
            self.open(MerchantDialog(self, self.app, merchant))
