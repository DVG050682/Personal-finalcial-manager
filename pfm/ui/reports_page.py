from pathlib import Path

from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QCheckBox, QFileDialog, QHBoxLayout, QLabel, QLineEdit, QVBoxLayout, QWidget

from ..i18n import LANGUAGES, tr
from ..services.app import App
from .common import attempt, button, fill, format_datetime, label, table
from .report_runner import ReportRunner


def open_path(path: Path) -> None:
    QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))


class ReportsPage(QWidget):
    def __init__(self, app: App, runner: ReportRunner):
        super().__init__()
        self.app, self.runner = app, runner
        runner.changed.connect(self.refresh)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 24, 28, 24)
        layout.setSpacing(12)
        layout.addWidget(label(tr("nav.reports"), "title"))
        layout.addWidget(label(tr("reports.help"), "help"))
        row = QHBoxLayout()
        self.update_button = button(tr("reports.update"), runner.start, primary=True)
        self.open_file = button(tr("reports.open"), self.on_open)
        row.addWidget(self.update_button)
        row.addWidget(self.open_file)
        row.addStretch()
        layout.addLayout(row)
        self.message = label("", "help")
        layout.addWidget(self.message)
        self.table = table([tr("settings.language"), tr("reports.file"), tr("reports.when")])
        self.table.itemSelectionChanged.connect(self.update_buttons)
        self.table.doubleClicked.connect(self.on_open)
        self.table.setMaximumHeight(170)
        layout.addWidget(self.table)
        folder = QHBoxLayout()
        self.folder = QLineEdit()
        self.folder.setReadOnly(True)
        folder.addWidget(QLabel(tr("reports.folder")))
        folder.addWidget(self.folder, 1)
        folder.addWidget(button(tr("reports.change"), self.on_change))
        folder.addWidget(button(tr("settings.open_folder"), self.on_open_folder))
        layout.addLayout(folder)
        self.auto = QCheckBox(tr("reports.auto"))
        self.auto.clicked.connect(lambda on: self.app.settings.set("reports_auto", on))
        layout.addWidget(self.auto)
        layout.addStretch()

    def refresh(self) -> None:
        self.paths, rows = [], []
        for language, (path, row) in self.app.reports.files().items():
            exists = path.exists()
            when = tr("reports.never")
            if row and row.path == str(path):
                when = format_datetime(row.generated_at.astimezone().replace(tzinfo=None)) if exists else tr("reports.missing")
            self.paths.append(path)
            rows.append([LANGUAGES[language], path.name, when])
        fill(self.table, rows)
        self.folder.setText(str(self.app.reports.folder))
        self.auto.setChecked(self.app.settings.get("reports_auto"))
        self.message.setText(self.runner.message)
        self.message.setVisible(bool(self.runner.message))
        self.message.setObjectName("warning" if self.runner.failed else "help")
        self.message.style().polish(self.message)
        self.update_button.setEnabled(not self.runner.running)
        self.update_buttons()

    def update_buttons(self) -> None:
        row = self.table.currentRow()
        self.open_file.setEnabled(row >= 0 and self.paths[row].exists())

    def on_open(self) -> None:
        if self.open_file.isEnabled():
            open_path(self.paths[self.table.currentRow()])

    def on_open_folder(self) -> None:
        def run():
            self.app.reports.folder.mkdir(parents=True, exist_ok=True)
            open_path(self.app.reports.folder)
        attempt(self, run)

    def on_change(self) -> None:
        name = QFileDialog.getExistingDirectory(self, tr("reports.folder"), str(self.app.reports.folder))
        if name and attempt(self, lambda: self.app.reports.set_folder(Path(name))):
            self.refresh()
