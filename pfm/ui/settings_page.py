from PySide6.QtCore import QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QCheckBox, QComboBox, QFormLayout, QGroupBox, QHBoxLayout, QLabel, QLineEdit, QSpinBox,
                               QVBoxLayout, QWidget)

from .. import __version__
from ..classification.ai import MODELS
from ..core.currencies import CURRENCIES
from ..core.errors import AppError
from ..i18n import LANGUAGES, tr
from ..services.app import App
from ..services.classification import AI_KEY
from ..services.secrets import get_secret, set_secret
from .common import attempt, button, label
from .forms import combo
from .rates_dialog import RatesDialog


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
        currency = QHBoxLayout()
        currency.addWidget(self.currency)
        currency.addWidget(button(tr("settings.rates"), lambda: RatesDialog(self, self.app).exec()))
        currency.addStretch()
        form.addRow(tr("settings.currency"), currency)
        form.addRow("", label(tr("settings.currency_help"), "help"))
        form.addRow(tr("settings.backup_keep"), self.keep)
        form.addRow(tr("settings.data_folder"), folder)
        form.addRow(tr("settings.version"), QLabel(__version__))
        layout.addLayout(form)
        layout.addWidget(self._ai_box())
        row = QHBoxLayout()
        row.addWidget(button(tr("common.save"), self.on_save, primary=True))
        self.message = label("", "help")
        row.addWidget(self.message, 1)
        layout.addLayout(row)
        layout.addStretch()

    def _ai_box(self) -> QGroupBox:
        box = QGroupBox(tr("settings.ai"))
        form = QFormLayout(box)
        form.setSpacing(10)
        self.ai_enabled = QCheckBox(tr("settings.ai_enable"))
        self.ai_key = QLineEdit()
        self.ai_key.setEchoMode(QLineEdit.EchoMode.Password)
        self.ai_model = combo([(tr(f"ai_model.{m.split('-')[1]}"), m) for m in MODELS])
        self.ai_confidence = QSpinBox()
        self.ai_confidence.setRange(50, 100)
        self.ai_confidence.setSuffix(" %")
        self.ai_confidence.setFixedSize(200, 32)
        self.ai_model.setFixedWidth(320)
        self.delete_key = button(tr("settings.ai_key_delete"), self.on_delete_key)
        key = QHBoxLayout()
        key.addWidget(self.ai_key, 1)
        key.addWidget(self.delete_key)
        form.addRow(self.ai_enabled)
        form.addRow(label(tr("settings.ai_help"), "help"))
        form.addRow(tr("settings.ai_key"), key)
        form.addRow(tr("settings.ai_model"), self.ai_model)
        form.addRow(tr("settings.ai_confidence"), self.ai_confidence)
        return box

    def _show_key(self) -> None:
        saved = bool(get_secret(AI_KEY))
        self.ai_key.clear()
        self.ai_key.setPlaceholderText(tr("settings.ai_key_saved" if saved else "settings.ai_key_none"))
        self.delete_key.setEnabled(saved)

    def on_delete_key(self) -> None:
        if attempt(self, lambda: set_secret(AI_KEY, "")):
            self.app.settings.set("ai_enabled", False)
            self.refresh()

    def refresh(self) -> None:
        settings = self.app.settings
        self.language.setCurrentIndex(self.language.findData(settings.get("language")))
        self.currency.setCurrentText(settings.get("currency"))
        self.keep.setValue(settings.get("backup_keep"))
        self.ai_enabled.setChecked(settings.get("ai_enabled"))
        self.ai_model.setCurrentIndex(self.ai_model.findData(settings.get("ai_model")))
        self.ai_confidence.setValue(settings.get("ai_confidence"))
        attempt(self, self._show_key)
        self.message.clear()

    def on_save(self) -> None:
        settings = self.app.settings
        before = settings.get("language")

        def save():
            if key := self.ai_key.text().strip():
                set_secret(AI_KEY, key)
            if self.ai_enabled.isChecked() and not get_secret(AI_KEY):
                raise AppError("error.ai_key")
            settings.set("ai_enabled", self.ai_enabled.isChecked())
            settings.set("ai_model", self.ai_model.currentData())
            settings.set("ai_confidence", self.ai_confidence.value())
            self._show_key()
            settings.set("currency", self.currency.currentText())
            settings.set("backup_keep", self.keep.value())
            settings.set("language", self.language.currentData())

        if attempt(self, save):
            self.message.setText(tr("settings.saved"))
            if settings.get("language") != before:
                self.language_changed.emit()
