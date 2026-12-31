"""Formularios de personas, cuentas y tarjetas. Si los datos no valen, el formulario sigue abierto."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QComboBox, QDialog, QDialogButtonBox, QFormLayout, QLineEdit, QListWidget,
                               QListWidgetItem, QWidget)

from ..core.currencies import CURRENCIES
from ..core.enums import AccountType, CardType
from ..db.models import Account, Card, User
from ..i18n import tr
from ..services.app import App
from .common import attempt, label


class _Form(QDialog):
    def __init__(self, parent: QWidget, app: App, title: str, name: str):
        super().__init__(parent)
        self.app = app
        self.setWindowTitle(title)
        self.setMinimumWidth(460)
        self.form = QFormLayout(self)
        self.form.setSpacing(12)
        self.name = QLineEdit(name)
        self.name.setMaxLength(80)
        self.form.addRow(tr("common.name"), self.name)

    def add_buttons(self) -> None:
        buttons = QDialogButtonBox()
        save = buttons.addButton(tr("common.save"), QDialogButtonBox.ButtonRole.AcceptRole)
        save.setProperty("primary", True)
        buttons.addButton(tr("common.cancel"), QDialogButtonBox.ButtonRole.RejectRole)
        buttons.accepted.connect(lambda: attempt(self, self.save) and self.accept())
        buttons.rejected.connect(self.reject)
        self.form.addRow(buttons)

    def bank_field(self, current: str) -> QComboBox:
        combo = QComboBox()
        combo.setEditable(True)
        combo.setMinimumHeight(32)
        combo.addItems([b.name for b in self.app.people.banks()])
        combo.setCurrentText(current)
        combo.lineEdit().setMaxLength(80)
        return combo

    def save(self) -> None:
        raise NotImplementedError


def _combo(options: list[tuple[str, object]], current: object) -> QComboBox:
    combo = QComboBox()
    combo.setMinimumHeight(32)
    for text, value in options:
        combo.addItem(text, value)
    combo.setCurrentIndex(max(0, [v for _, v in options].index(current) if current is not None else 0))
    return combo


class UserDialog(_Form):
    def __init__(self, parent: QWidget, app: App, user: User | None = None):
        super().__init__(parent, app, tr("accounts.tab_people"), user.name if user else "")
        self.user_id = user.id if user else None
        self.add_buttons()

    def save(self) -> None:
        self.app.people.save_user(self.name.text(), self.user_id)


class AccountDialog(_Form):
    def __init__(self, parent: QWidget, app: App, account: Account | None = None):
        super().__init__(parent, app, tr("accounts.tab_accounts"), account.name if account else "")
        self.account_id = account.id if account else None
        holder_ids = {h.id for h in account.holders} if account else set()
        self.type = _combo([(tr(f"account_type.{t}"), t) for t in AccountType], account.type if account else None)
        self.bank = self.bank_field(account.bank.name if account and account.bank else "")
        self.currency = _combo([(c, c) for c in CURRENCIES],
                               account.currency if account else app.settings.get("currency"))
        self.holders = QListWidget()
        self.holders.setObjectName("choices")
        self.holders.setMaximumHeight(110)
        for user in app.people.users():
            if user.active or user.id in holder_ids:  # editar no debe quitar a quien ya no está activo
                item = QListWidgetItem(user.name, self.holders)
                item.setData(Qt.ItemDataRole.UserRole, user.id)
                item.setCheckState(Qt.CheckState.Checked if user.id in holder_ids else Qt.CheckState.Unchecked)
        self.iban = QLineEdit()
        if account and account.iban_last4:
            self.iban.setPlaceholderText(tr("accounts.iban_saved", last4=account.iban_last4))
        self.form.addRow(tr("common.type"), self.type)
        self.form.addRow(tr("common.bank"), self.bank)
        self.form.addRow(tr("common.currency"), self.currency)
        self.form.addRow(tr("accounts.holders"), self.holders)
        self.form.addRow(tr("accounts.iban"), self.iban)
        self.form.addRow("", label(tr("accounts.iban_help"), "help"))
        self.add_buttons()

    def save(self) -> None:
        items = [self.holders.item(i) for i in range(self.holders.count())]
        self.app.people.save_account(
            account_id=self.account_id, name=self.name.text(), type=AccountType(self.type.currentData()),
            bank=self.bank.currentText(), currency=self.currency.currentData(), iban=self.iban.text(),
            holder_ids=[i.data(Qt.ItemDataRole.UserRole) for i in items if i.checkState() == Qt.CheckState.Checked])


class CardDialog(_Form):
    def __init__(self, parent: QWidget, app: App, card: Card | None = None):
        super().__init__(parent, app, tr("accounts.tab_cards"), card.name if card else "")
        self.card_id = card.id if card else None
        self.type = _combo([(tr(f"card_type.{t}"), t) for t in CardType], card.type if card else None)
        self.account = _combo([(a.name, a.id) for a in app.people.accounts()
                               if a.active or (card and a.id == card.account_id)], card.account_id if card else None)
        self.holder = _combo([(u.name, u.id) for u in app.people.users()
                              if u.active or (card and u.id == card.holder_id)], card.holder_id if card else None)
        self.bank = self.bank_field(card.bank.name if card and card.bank else "")
        self.bank.lineEdit().setPlaceholderText(tr("accounts.card_bank_help"))
        self.last4 = QLineEdit(card.last4 or "" if card else "")
        self.last4.setMaxLength(4)  # así no se puede pegar el número completo
        self.form.addRow(tr("common.type"), self.type)
        self.form.addRow(tr("accounts.linked"), self.account)
        self.form.addRow(tr("accounts.holder"), self.holder)
        self.form.addRow(tr("common.bank"), self.bank)
        self.form.addRow(tr("accounts.last4"), self.last4)
        self.add_buttons()

    def save(self) -> None:
        self.app.people.save_card(
            card_id=self.card_id, name=self.name.text(), type=CardType(self.type.currentData()),
            account_id=self.account.currentData(), holder_id=self.holder.currentData(), bank=self.bank.currentText(),
            last4=self.last4.text())
