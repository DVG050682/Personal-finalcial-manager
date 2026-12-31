from PySide6.QtCore import QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QComboBox, QFormLayout, QHBoxLayout, QLabel, QLineEdit, QSpinBox, QVBoxLayout, QWidget

from .. import __version__
from ..core.currencies import CURRENCIES
from ..i18n import LANGUAGES, tr
from ..services.app import App
from .common import attempt, button, label


class SettingsPage(QWidget):
    language_changed = Signal()

    def __init__(self, app: App):
        super().__init__()
        self.app = app
        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 24, 28, 24)
        layout.setSpacing(14)
        layout.addWidget(label(tr("nav.settings"), "title"))
        self.language = QComboBox()
        for code, name in LANGUAGES.items():
            self.language.addItem(name, code)
        self.currency = QComboBox()
        self.currency.addItems(list(CURRENCIES))
        self.keep = QSpinBox()
        self.keep.setRange(5, 365)
        for field in (self.language, self.currency, self.keep):
            field.setFixedSize(200, 32)
        folder = QHBoxLayout()
        path = QLineEdit(str(app.paths.root))
        path.setReadOnly(True)
        folder.addWidget(path, 1)
        folder.addWidget(button(tr("settings.open_folder"), lambda: QDesktopServices.openUrl(
            QUrl.fromLocalFile(str(app.paths.root)))))
        form = QFormLayout()
        form.setSpacing(12)
        form.addRow(tr("settings.language"), self.language)
        form.addRow(tr("settings.currency"), self.currency)
        form.addRow("", label(tr("settings.currency_help"), "help"))
        form.addRow(tr("settings.backup_keep"), self.keep)
        form.addRow(tr("settings.data_folder"), folder)
        form.addRow(tr("settings.version"), QLabel(__version__))
        layout.addLayout(form)
        row = QHBoxLayout()
        row.addWidget(button(tr("common.save"), self.on_save, primary=True))
        self.message = label("", "help")
        row.addWidget(self.message, 1)
        layout.addLayout(row)
        layout.addStretch()

    def refresh(self) -> None:
        settings = self.app.settings
        self.language.setCurrentIndex(self.language.findData(settings.get("language")))
        self.currency.setCurrentText(settings.get("currency"))
        self.keep.setValue(settings.get("backup_keep"))
        self.message.clear()

    def on_save(self) -> None:
        settings = self.app.settings
        before = settings.get("language")

        def save():
            settings.set("currency", self.currency.currentText())
            settings.set("backup_keep", self.keep.value())
            settings.set("language", self.language.currentData())

        if attempt(self, save):
            self.message.setText(tr("settings.saved"))
            if settings.get("language") != before:
                self.language_changed.emit()
