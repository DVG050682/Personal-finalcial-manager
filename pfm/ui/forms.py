"""Base de los formularios. Si los datos no valen, el formulario sigue abierto."""
from datetime import date
from decimal import Decimal

from PySide6.QtWidgets import (QComboBox, QDateEdit, QDialog, QDialogButtonBox, QDoubleSpinBox, QFormLayout, QVBoxLayout,
                               QWidget)

from ..core.enums import Ownership
from ..core.errors import AppError
from ..finance.periods import split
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


def date_field(day: date | None = None) -> QDateEdit:
    field = QDateEdit(day or date.today())
    field.setCalendarPopup(True)
    field.setMinimumHeight(32)
    field.setDisplayFormat("yyyy-MM-dd" if language() == "zh" else "dd/MM/yyyy")
    return field


def picked(field: QDateEdit) -> date:
    return field.date().toPython()


class OwnerBox(QWidget):
    """De quién es: una persona, conjunto o repartido por porcentajes."""

    def __init__(self, app: App, ownership: str = Ownership.JOINT, user_id: int | None = None, shares: dict | None = None):
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.kind = combo([(tr(f"ownership.{o}"), o) for o in Ownership], ownership)
        self.people = [u for u in app.people.users() if u.active or u.id == user_id or u.id in (shares or {})]
        self.person = combo([(u.name, u.id) for u in self.people], user_id)
        layout.addWidget(self.kind)
        layout.addWidget(self.person)
        self.percents, self.box = {}, QWidget()
        form = QFormLayout(self.box)
        form.setContentsMargins(0, 0, 0, 0)
        even = split(Decimal(100), [1] * len(self.people)) if self.people else []
        for user, part in zip(self.people, even):
            spin = QDoubleSpinBox()
            spin.setRange(0, 100)
            spin.setSuffix(" %")
            spin.setValue(float(shares.get(user.id, 0) if shares else part))
            spin.setMinimumHeight(30)
            self.percents[user.id] = spin
            form.addRow(user.name, spin)
        layout.addWidget(self.box)
        self.kind.currentIndexChanged.connect(self._show)
        self._show()

    def _show(self) -> None:
        self.person.setVisible(self.kind.currentData() == Ownership.INDIVIDUAL)
        self.box.setVisible(self.kind.currentData() == Ownership.SHARED)
        if self.window().isVisible():
            self.window().adjustSize()

    def value(self) -> tuple[Ownership, int | None, dict[int, Decimal]]:
        # El control solo da `float`: se pasa por texto con sus dos decimales.
        shares = {u: Decimal(f"{spin.value():.2f}") for u, spin in self.percents.items()}
        return Ownership(self.kind.currentData()), self.person.currentData(), {u: p for u, p in shares.items() if p}
