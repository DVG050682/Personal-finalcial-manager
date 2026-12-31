"""Preguntas al usuario sobre la categoría de un concepto. Nunca muestran el importe."""
from PySide6.QtWidgets import (QCheckBox, QDialog, QFormLayout, QHBoxLayout, QLineEdit, QVBoxLayout, QWidget)

from ..i18n import tr
from ..services.app import App
from ..services.classification import PendingConcept
from .category_dialogs import CategoryDialog
from .common import attempt, button, label
from .forms import CategoryBox

UNKNOWN, LATER = 2, 3


class CategoryPicker(QDialog):
    def __init__(self, parent: QWidget, app: App, kind: str, concepts: list[str], current: int | None = None):
        super().__init__(parent)
        self.app, self.kind = app, kind
        self.setWindowTitle(tr("classify.title"))
        self.setMinimumWidth(560)
        self.body = QVBoxLayout(self)
        self.body.setSpacing(12)
        self.body.addWidget(label("\n".join(concepts[:6]) + (f"\n… (+{len(concepts) - 6})" if concepts[6:] else ""), "subtitle"))
        self.hint = label(tr(f"classify.{kind}"), "help")
        self.body.addWidget(self.hint)
        self.form = QFormLayout()
        self.form.setSpacing(12)
        row = QHBoxLayout()
        self.category = CategoryBox(app, kind, current)
        row.addWidget(self.category, 1)
        row.addWidget(button(tr("common.new"), self.on_new))
        self.form.addRow(tr("review.category"), row)
        self.remember = QCheckBox(tr("classify.remember"))
        self.remember.setChecked(True)
        self.form.addRow("", self.remember)
        self.body.addLayout(self.form)
        self.buttons = QHBoxLayout()
        self.buttons.addStretch()
        self.extra_buttons()
        self.buttons.addWidget(button(tr("common.save"), lambda: attempt(self, self.category.value) and self.accept(), primary=True))
        self.body.addLayout(self.buttons)

    def extra_buttons(self) -> None:
        self.buttons.addWidget(button(tr("common.cancel"), self.reject))

    def on_new(self) -> None:
        dialog = CategoryDialog(self, self.app, kind=self.kind)
        if dialog.exec():
            self.category.load(dialog.category_id)


class ClassifyDialog(CategoryPicker):
    """Un concepto, o varios que se resuelven a la vez."""

    def __init__(self, parent: QWidget, app: App, items: list[PendingConcept], position: str = ""):
        first = items[0]
        super().__init__(parent, app, first.kind, [i.sample for i in items], first.suggestion_id)
        self.items = items
        lines = [position, tr(f"classify.{first.kind}")]
        if first.suggestion_id and first.reason:
            lines.append(f"{tr('classify.suggestion')}: {first.reason}")
        self.hint.setText(" · ".join(x for x in lines if x))
        self.merchant = QLineEdit(first.merchant)
        self.merchant.setMaxLength(120)
        self.form.insertRow(1, tr("classify.merchant"), self.merchant)

    def extra_buttons(self) -> None:
        for text, result in (("classify.stop", self.DialogCode.Rejected), ("classify.later", LATER), ("classify.unknown", UNKNOWN)):
            self.buttons.addWidget(button(tr(text), lambda r=result: self.done(int(getattr(r, "value", r)))))

    def apply(self, result: int) -> None:
        service = self.app.classification
        for item in self.items:
            if result == UNKNOWN:
                service.set_unknown(item.key, item.kind)
            elif result == 1:
                service.resolve(item.key, item.kind, self.category.value(), self.remember.isChecked(), self.merchant.text())
