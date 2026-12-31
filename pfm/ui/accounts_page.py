from collections.abc import Callable

from PySide6.QtWidgets import QDialog, QHBoxLayout, QTabWidget, QVBoxLayout, QWidget

from ..core.errors import AppError
from ..db.models import Account, Card, User
from ..i18n import tr
from ..services.app import App
from .account_dialogs import AccountDialog, CardDialog, UserDialog
from .common import attempt, button, fill, label, table


class _Tab(QWidget):
    """Tabla con añadir, editar y activar o desactivar."""

    def __init__(self, app: App, model: type, dialog: type[QDialog], headers: list[str],
                 load: Callable[[], list], row: Callable[[object], list[str]], changed: Callable[[], None],
                 missing: Callable[[], str | None] = lambda: None):
        super().__init__()
        self.app, self.model, self.dialog, self.load, self.row = app, model, dialog, load, row
        self.changed, self.missing = changed, missing
        self.items: list = []
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 12, 0, 0)
        buttons = QHBoxLayout()
        self.add = button(tr("common.add"), self.on_add, primary=True)
        self.edit = button(tr("common.edit"), self.on_edit)
        self.toggle = button(tr("common.deactivate"), self.on_toggle)
        for b in (self.add, self.edit, self.toggle):
            buttons.addWidget(b)
        buttons.addStretch()
        layout.addLayout(buttons)
        self.table = table([*headers, tr("common.status")])
        self.table.itemSelectionChanged.connect(self.update_buttons)
        self.table.doubleClicked.connect(lambda: self.on_edit())
        layout.addWidget(self.table)

    def current(self):
        rows = self.table.selectionModel().selectedRows()
        return self.items[rows[0].row()] if rows else None

    def refresh(self) -> None:
        self.items = self.load()
        fill(self.table, [[*self.row(i), tr("common.active" if i.active else "common.inactive")] for i in self.items])
        self.update_buttons()

    def update_buttons(self) -> None:
        item = self.current()
        self.edit.setEnabled(item is not None)
        self.toggle.setEnabled(item is not None)
        self.toggle.setText(tr("common.activate" if item is not None and not item.active else "common.deactivate"))

    def on_add(self) -> None:
        def check():
            if key := self.missing():
                raise AppError(key)
        if attempt(self, check) and self.dialog(self, self.app).exec():
            self.changed()

    def on_edit(self) -> None:
        if (item := self.current()) is not None and self.dialog(self, self.app, item).exec():
            self.changed()

    def on_toggle(self) -> None:
        item = self.current()
        if item is not None and attempt(self, lambda: self.app.people.set_active(self.model, item.id, not item.active)):
            self.changed()


class AccountsPage(QWidget):
    def __init__(self, app: App):
        super().__init__()
        people = app.people
        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 24, 28, 24)
        layout.addWidget(label(tr("nav.accounts"), "title"))
        layout.addWidget(label(tr("accounts.help"), "help"))

        def no_people():
            return None if people.users(only_active=True) else "accounts.need_people"

        def no_account():
            return no_people() or (None if people.accounts(only_active=True) else "accounts.need_account")

        self.people = _Tab(app, User, UserDialog, [tr("common.name")], people.users, lambda u: [u.name], self.refresh)
        self.accounts = _Tab(
            app, Account, AccountDialog,
            [tr("common.name"), tr("common.bank"), tr("common.type"), tr("accounts.holders"), tr("common.currency"),
             "IBAN"], people.accounts,
            lambda a: [a.name, a.bank.name if a.bank else "—", tr(f"account_type.{a.type}"),
                       ", ".join(h.name for h in a.holders), a.currency, f"•••• {a.iban_last4}" if a.iban_last4 else "—"],
            self.refresh, no_people)
        self.cards = _Tab(
            app, Card, CardDialog,
            [tr("common.name"), tr("common.bank"), tr("common.type"), tr("accounts.linked"), tr("accounts.holder"),
             tr("accounts.last4")], people.cards,
            lambda c: [c.name, c.bank.name if c.bank else "—", tr(f"card_type.{c.type}"), c.account.name, c.holder.name,
                       c.last4 or "—"],
            self.refresh, no_account)
        self.tabs = QTabWidget()
        for name in ("people", "accounts", "cards"):
            self.tabs.addTab(getattr(self, name), tr(f"accounts.tab_{name}"))
        layout.addWidget(self.tabs)

    def refresh(self) -> None:
        for tab in (self.people, self.accounts, self.cards):
            tab.refresh()
