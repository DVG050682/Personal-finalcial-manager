from pathlib import Path

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QFileDialog, QHBoxLayout, QMessageBox, QStackedWidget, QVBoxLayout, QWidget

from ..core.errors import AppError
from ..i18n import tr
from ..services.app import App
from .common import attempt, busy, button, error_text, fill, format_datetime, label, table
from .review_panel import ReviewPanel
from .statement_dialog import SKIP, StatementDialog


class ImportPage(QWidget):
    """Historial e inicio de importaciones o, si hay una sin terminar, su revisión."""

    started = Signal()  # hay filas nuevas en revisión

    def __init__(self, app: App):
        super().__init__()
        self.app = app
        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 24, 28, 24)
        self.stack, self.review, start = QStackedWidget(), ReviewPanel(app), QWidget()
        self.review.finished.connect(self.refresh)
        self.stack.addWidget(start)
        self.stack.addWidget(self.review)
        layout.addWidget(self.stack)

        column = QVBoxLayout(start)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(12)
        column.addWidget(label(tr("nav.import"), "title"))
        column.addWidget(label(tr("import.help"), "help"))
        row = QHBoxLayout()
        row.addWidget(button(tr("import.choose"), self.on_choose, primary=True))
        row.addStretch()
        column.addLayout(row)
        column.addSpacing(8)
        column.addWidget(label(tr("import.history"), "subtitle"))
        self.history = table([tr(f"import.{n}") for n in ("when", "mode")] + [tr("common.status")] + [
            tr(f"import.{n}") for n in ("files", "found", "imported", "duplicates")])
        column.addWidget(self.history, 1)

    def refresh(self) -> None:
        if batch := self.app.imports.open_batch():
            self.review.load(batch)
            self.stack.setCurrentWidget(self.review)
            return
        rows = []
        for batch in self.app.imports.history():
            counts = batch.summary or {}
            rows.append([format_datetime((batch.finished_at or batch.created_at).astimezone().replace(tzinfo=None)),
                         tr(f"import_mode.{batch.mode}"), tr(f"batch_status.{batch.status}"),
                         ", ".join(f.original_name for f in batch.files), str(sum(f.rows_found for f in batch.files)),
                         str(sum(f.rows_imported for f in batch.files)), str(counts.get("duplicates", "—"))])
        fill(self.history, rows)
        self.stack.setCurrentIndex(0)

    def on_choose(self) -> None:
        def check():
            if not self.app.people.accounts(only_active=True):
                raise AppError("import.need_account")
        if not attempt(self, check):
            return
        names, _ = QFileDialog.getOpenFileNames(self, tr("import.choose"), "",
                                                f"{tr('import.filter')} (*.xlsx *.xls *.csv *.ods *.txt)")
        if names:
            attempt(self, lambda: self.load([Path(n) for n in names]))

    def load(self, paths: list[Path]) -> None:
        """Lee, pregunta lo que falte y pasa a la revisión. Hasta entonces no se guarda nada."""
        with busy():
            drafts, errors = self.app.statements.prepare(paths)
        if errors:
            text = "\n".join([tr("import.not_read"), *(f"• {name}: {error_text(e)}" for name, e in errors)])
            if not drafts:
                QMessageBox.warning(self, tr("nav.import"), text)
                return
            question = f"{text}\n\n{tr('import.continue')}"
            if QMessageBox.question(self, tr("nav.import"), question) != QMessageBox.StandardButton.Yes:
                return
        ready = []
        for draft in drafts:
            answer = StatementDialog(self, self.app, draft).exec() if draft.needs_setup else 1
            if not answer:
                return
            if answer != SKIP:
                ready.append(draft)
        if ready:
            with busy():
                self.app.imports.start(ready, errors)
                self.refresh()
            self.started.emit()
