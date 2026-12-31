"""La ventana de verdad, sin mostrarla (Qt «offscreen»)."""
import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QMessageBox

import main
from pfm.db.models import User
from pfm.i18n import texts
from pfm.ui.account_dialogs import AccountDialog, CardDialog, UserDialog
from pfm.ui.main_window import MainWindow, apply_language


@pytest.fixture
def shown(monkeypatch):
    """Avisos mostrados. A las preguntas se responde que sí."""
    messages = []
    for name in ("warning", "information", "question"):
        def show(_parent, _title, text, *a, **k):
            messages.append(text)
            return QMessageBox.StandardButton.Yes
        monkeypatch.setattr(QMessageBox, name, show)
    return messages


@pytest.fixture
def window(app, shown):
    QApplication.instance() or QApplication([])
    apply_language("es")
    w = MainWindow(app)
    yield w
    w.close()
    apply_language("es")


def go(window, name):
    window.nav.setCurrentRow([n for n, _ in window.PAGES].index(name))
    return window.pages[name]


def test_whole_setup_through_dialogs(window, app, shown):
    page = go(window, "accounts")
    page.accounts.on_add()
    assert shown == [texts("es")["accounts.need_people"]]

    dialog = UserDialog(page, app)
    dialog.name.setText("Ana")
    dialog.save()

    dialog = AccountDialog(page, app)
    dialog.name.setText("Nómina")
    dialog.bank.setCurrentText("Banco Uno")
    dialog.holders.item(0).setCheckState(Qt.CheckState.Checked)
    dialog.iban.setText("ES91 2100 0418 4502 0005 1332")
    dialog.save()

    dialog = CardDialog(page, app)
    dialog.name.setText("Visa")
    dialog.last4.setText("1234")
    dialog.save()

    page.refresh()
    assert [page.accounts.table.item(0, c).text() for c in range(7)] == [
        "Nómina", "Banco Uno", "Cuenta corriente", "Ana", "EUR", "•••• 1332", "Activa"]
    assert page.cards.table.item(0, 1).text() == "Banco Uno"
    home = go(window, "home")
    assert [f.text() for f in home.figures.values()] == ["1", "1", "1", "0", "0"]


def test_editing_keeps_everything(window, app, account_id):
    luis = app.people.save_user("Luis")
    app.people.save_account(name="Nómina", type="savings", currency="USD", holder_ids=[1, luis], bank="Banco Uno",
                            iban="ES9121000418450200051332", account_id=account_id)
    app.people.set_active(User, luis, False)
    before = app.people.accounts()[0]
    AccountDialog(window, app, before).save()
    after = app.people.accounts()[0]
    assert [h.name for h in after.holders] == ["Ana", "Luis"]
    assert (after.type, after.currency, after.bank_id, after.iban_hash) == (
        before.type, before.currency, before.bank_id, before.iban_hash)


def test_deactivate_and_activate(window, app):
    app.people.save_user("Ana")
    tab = go(window, "accounts").people
    assert not tab.toggle.isEnabled()
    tab.table.selectRow(0)
    tab.toggle.click()
    assert not app.people.users()[0].active and tab.toggle.text() == "Activar"
    tab.toggle.click()
    assert app.people.users()[0].active


@pytest.mark.parametrize("code, title, housing", [("en", "Settings", "Housing"), ("zh", "设置", "住房")])
def test_change_language(window, app, code, title, housing):
    page = go(window, "settings")
    page.language.setCurrentIndex(page.language.findData(code))
    page.on_save()
    QApplication.processEvents()
    assert window.nav.currentItem().text() == title and app.settings.get("language") == code
    assert go(window, "categories").tree.topLevelItem(0).text(0) == housing


def test_backup_and_restore_from_window(window, app, shown):
    app.people.save_user("Ana")
    page = go(window, "backups")
    page.on_create()
    app.people.save_user("Luis")
    page.table.selectRow(0)
    page.restore.click()
    QApplication.processEvents()
    assert shown[-1] == "Copia restaurada."
    assert [u.name for u in app.people.users()] == ["Ana"]
    assert go(window, "home").figures["people"].text() == "1"


def test_damaged_database_offers_latest_backup(window, app, shown):
    app.people.save_user("Ana")
    app.backups.create()
    app.close()
    app.paths.database.write_bytes(b"\xff" * 5000)
    assert main.open_or_restore(app)
    assert "dañada" in shown[0] and [u.name for u in app.people.users()] == ["Ana"]
