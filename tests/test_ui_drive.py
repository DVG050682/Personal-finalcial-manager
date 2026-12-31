import json
from datetime import date

import pytest
from test_drive import GOOD, connected, google  # noqa: F401
from test_ledger import put
from test_ui import go, shown, window  # noqa: F401
from test_ui_finance import cells, finish

from pfm.drive import oauth


@pytest.fixture
def page(connected, window):  # noqa: F811
    return go(window, "drive")


def visible(page):
    return [n for n in ("client", "connect_button", "cancel", "disconnect_button", "sync", "open", "share")
            if not getattr(page, n).isHidden()]


def test_first_connection(window, app, google, tmp_path, monkeypatch):  # noqa: F811
    page = go(window, "drive")
    assert visible(page) == ["client"] and "credenciales" in page.status.text()
    (tmp_path / "c.json").write_text(json.dumps(GOOD))
    monkeypatch.setattr("pfm.ui.drive_page.QFileDialog.getOpenFileName", lambda *a: (str(tmp_path / "c.json"), ""))
    page.on_client()
    assert visible(page) == ["client", "connect_button"]
    page.connect_button.click()  # nadie contesta en el navegador
    assert "cancel" in visible(page) and window.drive.connecting
    page.cancel.click()
    finish(window.drive)
    assert page.message.text() == "Conexión cancelada." and visible(page) == ["client", "connect_button"]
    monkeypatch.setattr(oauth, "authorize", lambda *a, **k: ("refresh", "access"))
    page.connect_button.click()
    finish(window.drive)
    assert page.status.text() == "Conectado como ana@example.com." and "sync" in visible(page)


def test_sync_share_and_conflict(page, window, google, connected, shown, monkeypatch):  # noqa: F811
    page.sync.click()
    finish(window.drive)
    assert page.message.text() == "Informes subidos: 3. Ya estaban al día: 0." and cells(page.table, 0)[1] == "Al día"
    monkeypatch.setattr("pfm.ui.drive_page.QInputDialog.getText", lambda *a: ("luis@example.com", True))
    page.share.click()
    finish(window.drive)
    assert google.shared and "luis@example.com" in page.message.text()
    google.edit(google.reports()["Finanzas_ES.xlsx"]["id"])
    connected.reports.update(date(2026, 1, 20))
    page.sync.click()
    finish(window.drive)  # se pregunta, se acepta y se vuelve a subir
    finish(window.drive)
    assert "Finanzas_ES.xlsx" in shown[-1] and cells(page.table, 0)[1] == "Al día" and not window.drive.failed


def test_automatic_upload_after_reports(page, window, google, connected):  # noqa: F811
    window.reports.start()
    finish(window.reports)
    assert not google.files  # sin activarlo, no sale nada
    page.auto.click()
    finish(window.drive)
    assert len(google.reports()) == 3
    put(connected, 1, "PAN", "-1", date(2026, 1, 6))
    window.reports.start()
    finish(window.reports)
    finish(window.drive)
    assert not connected.drive.pending()
    page.disconnect_button.click()
    assert not page.auto.isChecked() and visible(page) == ["client", "connect_button"]
