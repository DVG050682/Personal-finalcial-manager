from datetime import date
from pathlib import Path

from PySide6.QtCore import QLocale, Signal
from PySide6.QtWidgets import QFileDialog, QHBoxLayout, QMessageBox, QVBoxLayout, QWidget

from ..i18n import tr
from ..services.app import App
from .common import attempt, button, fill, format_datetime, label, table


class BackupsPage(QWidget):
    restored = Signal()

    def __init__(self, app: App):
        super().__init__()
        self.app = app
        self.items = []
        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 24, 28, 24)
        layout.addWidget(label(tr("nav.backups"), "title"))
        layout.addWidget(label(tr("backups.help"), "help"))
        buttons = QHBoxLayout()
        self.restore = button(tr("backups.restore"), self.on_restore)
        for b in (button(tr("backups.create"), self.on_create, primary=True),
                  button(tr("backups.export"), self.on_export), self.restore,
                  button(tr("backups.restore_file"), self.on_restore_file)):
            buttons.addWidget(b)
        buttons.addStretch()
        layout.addLayout(buttons)
        self.table = table([tr("backups.when"), tr("backups.reason"), tr("backups.size")])
        self.table.itemSelectionChanged.connect(self.update_buttons)
        layout.addWidget(self.table)

    def refresh(self) -> None:
        self.items = self.app.backups.list()
        fill(self.table, [[format_datetime(b.created_at), tr(f"backup_reason.{b.reason}"),
                           QLocale().formattedDataSize(b.size)] for b in self.items])
        self.update_buttons()

    def update_buttons(self) -> None:
        self.restore.setEnabled(bool(self.table.selectionModel().selectedRows()))

    def on_create(self) -> None:
        if attempt(self, self.app.backups.create):
            self.refresh()
            QMessageBox.information(self, tr("nav.backups"), tr("backups.created"))

    def on_export(self) -> None:
        name, _ = QFileDialog.getSaveFileName(self, tr("backups.export"), f"finance-{date.today()}.sqlite",
                                              f"{tr('backups.filter')} (*.sqlite)")
        if name and attempt(self, lambda: self.app.backups.export(Path(name))):
            QMessageBox.information(self, tr("nav.backups"), tr("backups.created"))

    def on_restore(self) -> None:
        if rows := self.table.selectionModel().selectedRows():
            item = self.items[rows[0].row()]
            self.confirm_restore(item.path, format_datetime(item.created_at))

    def on_restore_file(self) -> None:
        name, _ = QFileDialog.getOpenFileName(self, tr("backups.restore_file"), "",
                                              f"{tr('backups.filter')} (*.sqlite)")
        if name:
            self.confirm_restore(Path(name), Path(name).name)

    def confirm_restore(self, path: Path, name: str) -> None:
        answer = QMessageBox.question(self, tr("nav.backups"), tr("backups.confirm", name=name),
                                      defaultButton=QMessageBox.StandardButton.No)
        if answer == QMessageBox.StandardButton.Yes and attempt(self, lambda: self.app.restore(path)):
            QMessageBox.information(self, tr("nav.backups"), tr("backups.restored"))
            self.restored.emit()
