from PySide6.QtCore import Signal
from PySide6.QtWidgets import QAbstractItemView, QHBoxLayout, QHeaderView, QMessageBox, QVBoxLayout, QWidget

from ..core.errors import AppError
from ..i18n import language, tr
from ..services.app import App
from .classify_dialog import ClassifyDialog
from .common import attempt, button, busy, fill, label, show_error, table


class ClassifyPage(QWidget):
    """Bandeja de conceptos sin clasificar. No enseña importes."""

    ask_ai = Signal()

    def __init__(self, app: App):
        super().__init__()
        self.app, self.items = app, []
        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 24, 28, 24)
        layout.setSpacing(12)
        layout.addWidget(label(tr("nav.classify"), "title"))
        layout.addWidget(label(tr("classify.help"), "help"))
        row = QHBoxLayout()
        self.ask = button(tr("classify.ask"), self.on_ask, primary=True)
        self.together = button(tr("classify.together"), self.on_together)
        self.ai = button(tr("classify.ai"), self.on_ai)
        for widget in (self.ask, self.together, self.ai):
            row.addWidget(widget)
        row.addStretch()
        layout.addLayout(row)
        self.table = table([tr("field.concept"), tr("review.type"), tr("classify.movements"), tr("common.status"),
                            tr("classify.suggestion")])
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        for column, width in ((1, 100), (2, 110), (3, 130), (4, 230)):
            self.table.setColumnWidth(column, width)
        self.table.itemSelectionChanged.connect(self.update_buttons)
        self.table.itemDoubleClicked.connect(lambda _: self.on_ask())
        layout.addWidget(self.table, 1)
        self.count, self.message = label("", "help"), label("", "help")
        layout.addWidget(self.count)
        layout.addWidget(self.message)

    def refresh(self) -> None:
        names = {n.id: n.name for p in self.app.categories.tree(language()) for n in (p, *p.children)}
        with busy():
            self.app.classification.classify_pending()
            self.items = self.app.classification.pending()
        fill(self.table, [[i.sample, tr(f"transaction_type.{i.kind}"), str(i.count), tr(f"classification.{i.status}"),
                           names.get(i.suggestion_id, "")] for i in self.items])
        self.count.setText(tr("classify.count", count=len(self.items)) if self.items else tr("classify.empty"))
        self.update_buttons()

    def update_buttons(self) -> None:
        self.ask.setEnabled(bool(self.items))
        self.ai.setEnabled(bool(self.items))
        self.together.setEnabled(len(self.selected()) > 1)

    def selected(self) -> list:
        return [self.items[i.row()] for i in self.table.selectionModel().selectedRows()]

    def on_ask(self) -> None:
        """Los elegidos o, si no hay, todos."""
        items = self.selected() or self.items
        for number, item in enumerate(items, 1):
            dialog = ClassifyDialog(self, self.app, [item], f"{number} / {len(items)}")
            result = dialog.exec()
            if not result or not attempt(self, lambda: dialog.apply(result)):
                break
        self.refresh()

    def on_together(self) -> None:
        items = self.selected()
        if len({i.kind for i in items}) > 1:
            show_error(self, AppError("classify.same_kind"))
            return
        dialog = ClassifyDialog(self, self.app, items)
        result = dialog.exec()
        attempt(self, lambda: dialog.apply(result))
        self.refresh()

    def on_ai(self) -> None:
        def check() -> None:
            if not self.app.classification.ai_enabled():
                raise AppError("classify.ai_off")
            questions.extend(self.app.classification.ai_questions())
            if not questions:
                raise AppError("classify.ai_nothing")
        questions: list[str] = []
        if not attempt(self, check):
            return
        sample = "\n".join(questions[:15]) + ("\n…" if questions[15:] else "")
        text = tr("classify.ai_question", count=len(questions), sample=sample)
        if QMessageBox.question(self, tr("classify.ai"), text) == QMessageBox.StandardButton.Yes:
            self.message.setText(tr("classify.ai_running"))
            self.ask_ai.emit()

    def show_result(self, count: int, error: str) -> None:
        self.message.setText(error or (tr("classify.ai_done", count=count) if count else ""))
