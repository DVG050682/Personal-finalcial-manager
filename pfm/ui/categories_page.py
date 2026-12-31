from PySide6.QtWidgets import QHeaderView, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget

from ..i18n import language, tr
from ..services.app import App
from .common import label


class CategoriesPage(QWidget):
    def __init__(self, app: App):
        super().__init__()
        self.app = app
        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 24, 28, 24)
        layout.addWidget(label(tr("nav.categories"), "title"))
        layout.addWidget(label(tr("categories.help"), "help"))
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels([tr("common.name"), tr("categories.code")])
        self.tree.header().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        layout.addWidget(self.tree)

    def refresh(self) -> None:
        self.tree.clear()
        for category in self.app.categories.tree(language()):
            parent = QTreeWidgetItem(self.tree, [category.name, category.code])
            for child in category.children:
                QTreeWidgetItem(parent, [child.name, child.code])
        self.tree.expandAll()
