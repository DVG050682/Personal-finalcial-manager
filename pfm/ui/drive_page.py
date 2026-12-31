from pathlib import Path

from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QCheckBox, QFileDialog, QHBoxLayout, QInputDialog, QLabel, QLineEdit, QMessageBox, QVBoxLayout,
                               QWidget)

from ..i18n import tr
from ..services.app import App
from .common import attempt, busy, button, fill, format_datetime, label, table
from .drive_runner import DriveRunner


class DrivePage(QWidget):
    def __init__(self, app: App, runner: DriveRunner):
        super().__init__()
        self.app, self.runner = app, runner
        runner.changed.connect(self.refresh)
        runner.conflict.connect(self.on_conflict)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 24, 28, 24)
        layout.setSpacing(12)
        layout.addWidget(label(tr("nav.drive"), "title"))
        layout.addWidget(label(tr("drive.help"), "help"))
        layout.addWidget(label(tr("drive.permission"), "help"))
        self.status = label("", "subtitle")
        layout.addWidget(self.status)
        self.client = button(tr("drive.load_client"), self.on_client)
        self.connect_button = button(tr("drive.connect"), runner.connect_account, primary=True)
        self.cancel = button(tr("common.cancel"), runner.cancel)
        self.disconnect_button = button(tr("drive.disconnect"), self.on_disconnect)
        self.sync = button(tr("drive.sync"), runner.sync, primary=True)
        self.open = button(tr("drive.open"), self.on_open)
        self.share = button(tr("drive.share"), self.on_share)
        row = QHBoxLayout()
        for widget in (self.sync, self.connect_button, self.cancel, self.open, self.share, self.client, self.disconnect_button):
            row.addWidget(widget)
        row.addStretch()
        layout.addLayout(row)
        self.message = label("", "help")
        layout.addWidget(self.message)
        self.table = table([tr("reports.file"), tr("drive.state"), tr("drive.last")])
        self.table.setMaximumHeight(170)
        layout.addWidget(self.table)
        folder = QHBoxLayout()
        self.folder = QLineEdit()
        self.folder.setMaxLength(100)
        self.rename = button(tr("drive.rename"), lambda: runner.rename(self.folder.text()) if self.folder.text().strip() else None)
        folder.addWidget(QLabel(tr("drive.folder")))
        folder.addWidget(self.folder, 1)
        folder.addWidget(self.rename)
        layout.addLayout(folder)
        layout.addWidget(label(tr("drive.folder_help"), "help"))
        self.auto = QCheckBox(tr("drive.auto"))
        self.auto.clicked.connect(self.on_auto)
        layout.addWidget(self.auto)
        layout.addStretch()

    def refresh(self) -> None:
        attempt(self, self._show)

    def _show(self) -> None:
        drive, settings, idle = self.app.drive, self.app.settings, not self.runner.running
        account, client = drive.account(), drive.has_client()
        self.status.setText(tr("drive.connected", account=account) if account else
                            tr("drive.not_connected" if client else "drive.no_client"))
        for widget, shown in ((self.client, not account), (self.connect_button, client and not account),
                              (self.cancel, self.runner.connecting), (self.disconnect_button, account), (self.sync, account),
                              (self.open, account), (self.share, account)):
            widget.setVisible(bool(shown))
        for widget in (self.client, self.connect_button, self.disconnect_button, self.sync, self.rename):
            widget.setEnabled(idle)
        has_folder = drive.folder_url() is not None
        self.open.setEnabled(has_folder)
        self.share.setEnabled(has_folder and idle)
        self.auto.setEnabled(bool(account))
        self.auto.setChecked(settings.get("drive_auto"))
        if not self.folder.hasFocus():
            self.folder.setText(settings.get("drive_folder_name"))
        fill(self.table, [[f.name, tr(f.error) if f.error else tr(f"drive.state_{f.state}"),
                           format_datetime(f.synced_at.astimezone().replace(tzinfo=None)) if f.synced_at else "—"]
                          for f in drive.files()])
        self.message.setText(self.runner.message)
        self.message.setVisible(bool(self.runner.message))
        self.message.setObjectName("warning" if self.runner.failed else "help")
        self.message.style().polish(self.message)

    def on_client(self) -> None:
        name, _ = QFileDialog.getOpenFileName(self, tr("drive.load_client"), "", f"{tr('drive.client_filter')} (*.json)")
        if name:
            attempt(self, lambda: self.app.drive.load_client(Path(name)))
            self.refresh()

    def on_disconnect(self) -> None:
        if QMessageBox.question(self, tr("nav.drive"), tr("drive.disconnect_question")) == QMessageBox.StandardButton.Yes:
            with busy():
                attempt(self, self.app.drive.disconnect)
            self.runner.message = ""
            self.refresh()

    def on_auto(self, on: bool) -> None:
        self.app.settings.set("drive_auto", on)
        if on:
            self.runner.automatic()

    def on_open(self) -> None:
        QDesktopServices.openUrl(QUrl(self.app.drive.folder_url()))

    def on_share(self) -> None:
        email, accepted = QInputDialog.getText(self, tr("drive.share"), tr("drive.share_email"))
        if accepted and email.strip():
            self.runner.share(email.strip())

    def on_conflict(self, names: list[str]) -> None:
        question = tr("drive.conflict_question", files="\n".join(names))
        answer = QMessageBox.question(self, tr("nav.drive"), question, defaultButton=QMessageBox.StandardButton.No)
        if answer == QMessageBox.StandardButton.Yes:
            self.runner.sync(force=True)
