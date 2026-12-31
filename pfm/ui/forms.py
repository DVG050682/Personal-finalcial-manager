"""Base de los formularios. Si los datos no valen, el formulario sigue abierto."""
from PySide6.QtWidgets import QComboBox, QDialog, QDialogButtonBox, QFormLayout, QWidget

from ..core.errors import AppError
from ..i18n import language, tr
from ..services.app import App
from .common import attempt


class Form(QDialog):
    def __init__(self, parent: QWidget, app: App, title: str):
        super().__init__(parent)
        self.app = app
        self.setWindowTitle(title)
        self.setMinimumWidth(460)
        self.form = QFormLayout(self)
        self.form.setSpacing(12)

    def add_buttons(self) -> None:
        buttons = QDialogButtonBox()
        save = buttons.addButton(tr("common.save"), QDialogButtonBox.ButtonRole.AcceptRole)
        save.setProperty("primary", True)
        buttons.addButton(tr("common.cancel"), QDialogButtonBox.ButtonRole.RejectRole)
        buttons.accepted.connect(lambda: attempt(self, self.save) and self.accept())
        buttons.rejected.connect(self.reject)
        self.form.addRow(buttons)

    def save(self) -> None:
        raise NotImplementedError


def combo(options: list[tuple[str, object]], current: object = None) -> QComboBox:
    widget = QComboBox()
    widget.setMinimumHeight(32)
    for text, value in options:
        widget.addItem(text, value)
    widget.setCurrentIndex(max(0, [v for _, v in options].index(current) if current is not None else 0))
    return widget


def category_options(app: App, kind: str | None = None, keep: int | None = None) -> list[tuple[str, int]]:
    """Categorías activas, con las subcategorías sangradas. `keep`: la actual, aunque esté desactivada."""
    return [(("" if node is parent else "      ") + node.name, node.id)
            for parent in app.categories.tree(language()) if kind in (None, parent.kind)
            for node in (parent, *parent.children) if node.active or node.id == keep]


class CategoryBox(QComboBox):
    """Selector que empieza vacío, para no elegir nada sin querer."""

    def __init__(self, app: App, kind: str | None = None, current: int | None = None, optional: bool = False):
        super().__init__()
        self.app, self.kind, self.optional = app, kind, optional
        self.setMinimumHeight(32)
        self.setMaxVisibleItems(20)
        self.load(current)

    def load(self, current: int | None) -> None:
        self.clear()
        if self.optional:
            self.addItem(tr("common.none"), None)
        for text, value in category_options(self.app, self.kind, current):
            self.addItem(text, value)
        self.setCurrentIndex(self.findData(current) if current else 0 if self.optional else -1)

    def value(self) -> int | None:
        if self.currentIndex() < 0:
            raise AppError("error.category_required")
        return self.currentData()
