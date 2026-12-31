"""Google Drive contra un servidor de mentira. Con una cuenta real no se ha probado."""
import base64
import hashlib
import json
import threading
import urllib.error
import urllib.request
from datetime import date
from urllib.parse import parse_qs, urlsplit

import pytest
from fake_google import FakeGoogle
from test_imports import fails
from test_ledger import put

from pfm.drive import http, oauth
from pfm.drive.api import Drive
from pfm.drive.oauth import Client, authorize
from pfm.services.drive import CLIENT, TOKEN, DriveState
from pfm.services.secrets import set_secret

GOOD = {"installed": {"client_id": "1-a.apps.googleusercontent.com", "client_secret": "s"}}


@pytest.fixture
def google(monkeypatch):
    fake = FakeGoogle()
    for target in (oauth.authorize, oauth.refresh, oauth.revoke):
        monkeypatch.setattr(target, "__defaults__", tuple(fake if d is http.send else d for d in target.__defaults__))
    monkeypatch.setattr(Drive.__init__, "__defaults__", (fake, (0, 0)))
    return fake


@pytest.fixture
def connected(app, account_id, google):
    put(app, account_id, "CAFE", "-2", date(2026, 1, 5))
    app.reports.update(date(2026, 1, 9))
    set_secret(CLIENT, Client("1-a.apps.googleusercontent.com", "s").to_secret())
    app.drive.store_account(("refresh", "ana@example.com"))
    return app


def run(app, force=False):
    answer = app.drive.sync_job(force)()
    app.drive.store(answer)
    return answer[0]


def states(app):
    return {f.state for f in app.drive.files()}


# --- subida --------------------------------------------------------------------------------
def test_uploads_only_the_three_reports(connected, google):
    assert states(connected) == {DriveState.NEVER}
    result = run(connected)
    assert set(google.reports()) == {"Finanzas_ES.xlsx", "Finances_EN.xlsx", "Finances_ZH.xlsx"} and len(google.files) == 4
    folder = google.files[result.folder_id]
    assert folder["name"] == "Finanzas" and all(f["parents"] == [folder["id"]] for f in google.reports().values())
    assert states(connected) == {DriveState.SYNCED} and not connected.drive.pending()


def test_updates_the_same_files(connected, google):
    run(connected)
    ids = {f["id"] for f in google.reports().values()}
    assert not any(o.uploaded for o in run(connected).outcomes)
    put(connected, 1, "PAN", "-1", date(2026, 1, 6))
    connected.reports.update(date(2026, 1, 9))
    assert states(connected) == {DriveState.PENDING}
    assert all(o.uploaded for o in run(connected).outcomes) and {f["id"] for f in google.reports().values()} == ids
    assert google.reports()["Finanzas_ES.xlsx"]["content"] == (connected.reports.folder / "Finanzas_ES.xlsx").read_bytes()


def test_does_not_overwrite_changes_made_in_drive(connected, google):
    run(connected)
    file = google.reports()["Finances_EN.xlsx"]
    google.edit(file["id"])
    connected.reports.update(date(2026, 1, 10))
    result = run(connected)
    assert result.conflicts == ["en"] and file["content"] == b"cambiado a mano"
    assert [f.error for f in connected.drive.files()] == [None, "error.drive_conflict", None]
    assert run(connected, force=True).conflicts == [] and file["content"] != b"cambiado a mano"
    assert states(connected) == {DriveState.SYNCED}


def test_lost_references_do_not_duplicate(connected, google):
    """Se cerró antes de guardar las referencias, o se restauró una copia antigua."""
    connected.drive.sync_job()()
    run(connected)
    assert len(google.files) == 4 and states(connected) == {DriveState.SYNCED}


def test_deleted_in_drive_is_created_again(connected, google):
    first = run(connected).folder_id
    for f in google.files.values():
        f["trashed"] = True
    assert run(connected).folder_id != first and len(google.reports()) == 3


def test_modified_local_file_is_not_uploaded(connected, google):
    (connected.reports.folder / "Finanzas_ES.xlsx").write_bytes(b"otra cosa")
    fails("error.drive_local", connected.drive.sync_job)


def test_regenerated_while_uploading_stays_pending(connected):
    job = connected.drive.sync_job()
    connected.reports.update(date(2026, 1, 11))
    connected.drive.store(job())
    assert states(connected) == {DriveState.PENDING}


# --- errores -------------------------------------------------------------------------------
def test_temporary_errors_are_retried(connected, google):
    google.fail = [(503, "backendError"), (403, "rateLimitExceeded")]
    assert all(o.uploaded for o in run(connected).outcomes)


@pytest.mark.parametrize("status, reason, key", [(403, "storageQuotaExceeded", "error.drive_full"),
                                                  (403, "accessNotConfigured", "error.drive_disabled"),
                                                  (400, "badRequest", "error.drive_api")])
def test_known_errors(connected, google, status, reason, key):
    google.fail = [(status, reason)]
    fails(key, connected.drive.sync_job())


def test_one_failure_does_not_stop_the_rest(connected, google):
    run(connected)
    connected.reports.update(date(2026, 1, 12))
    google.fail = [(200, "x")]
    google.calls.clear()
    job = connected.drive.sync_job()
    google.fail = []
    original = google._write
    google._write = lambda session, body: http.Response(507, b"") if len(google.calls) < 8 else original(session, body)
    connected.drive.store(job())
    errors = [f.error for f in connected.drive.files()]
    assert errors.count("error.drive_api") >= 1 and errors.count(None) >= 1


def test_expired_access_is_renewed_and_revoked_is_reported(connected, google):
    run(connected)
    job = connected.drive.sync_job()
    google.valid = set()
    job()
    google.expired = True
    fails("error.drive_expired", connected.drive.sync_job())


def test_offline(monkeypatch):
    def down(*a, **k):
        raise urllib.error.URLError("sin red")
    monkeypatch.setattr(urllib.request, "urlopen", down)
    fails("error.drive_offline", http.send, "GET", "https://example.invalid", {}, None)


# --- cuenta y carpeta ----------------------------------------------------------------------
def test_share_rename_and_disconnect(connected, google, vault):
    fails("error.drive_folder_first", connected.drive.share_job, "luis@example.com")
    folder = run(connected).folder_id
    fails("error.email_invalid", connected.drive.share_job, "luis")
    connected.drive.share_job("luis@example.com")()
    assert google.shared == [(folder, {"role": "reader", "type": "user", "emailAddress": "luis@example.com"})]
    connected.drive.rename_job(" Casa ")()
    assert google.files[folder]["name"] == "Casa"
    connected.drive.disconnect()
    assert connected.drive.account() == "" and TOKEN not in vault and google.expired and len(google.reports()) == 3


@pytest.mark.parametrize("text", ["", "[]", "{}", '{"web": {"client_id": "1.apps.googleusercontent.com"}}',
                                  '{"installed": {"client_id": "otra cosa"}}'])
def test_wrong_client_files(app, tmp_path, text):
    (tmp_path / "c.json").write_text(text)
    fails("error.drive_client", app.drive.load_client, tmp_path / "c.json")


def test_client_is_kept_only_in_the_vault(app, tmp_path, vault):
    (tmp_path / "c.json").write_text(json.dumps(GOOD))
    app.drive.load_client(tmp_path / "c.json")
    assert app.drive.has_client() and "1-a" in vault[CLIENT] and b"1-a.apps" not in app.paths.database.read_bytes()


# --- permiso -------------------------------------------------------------------------------
def visit(changes):
    """Hace de navegador: Google devuelve al programa el código y el mismo «state»."""
    seen = {}

    def browse(url):
        query = {k: v[0] for k, v in parse_qs(urlsplit(url).query).items()}
        seen.update(query)

        def go():
            for extra in changes(query):
                try:
                    with urllib.request.urlopen(f"{query['redirect_uri']}/?{extra}", timeout=5) as r:
                        seen["page"] = r.read().decode()
                except urllib.error.HTTPError as e:
                    seen["rejected"] = e.code
        seen["thread"] = threading.Thread(target=go, daemon=True)
        seen["thread"].start()
    return browse, seen


def ask(browse, google, wait=10.0, cancelled=None):
    return authorize(Client("id", "secret"), ("bien <b>", "mal"), cancelled or threading.Event(), google, browse, wait)


def test_authorization():
    google = FakeGoogle()
    browse, seen = visit(lambda q: ["code=robado&state=otro", f"code=c1&state={q['state']}"])
    assert ask(browse, google)[0] == "refresh"
    seen["thread"].join(10)  # que el «navegador» acabe de leer la página
    assert seen["rejected"] == 404 and "bien &lt;b&gt;" in seen["page"]
    assert seen["scope"] == oauth.SCOPE and seen["redirect_uri"].startswith("http://127.0.0.1:")
    digest = hashlib.sha256(google.form["code_verifier"].encode()).digest()
    assert base64.urlsafe_b64encode(digest).rstrip(b"=").decode() == seen["code_challenge"] and google.form["code"] == "c1"


def test_authorization_refused():
    browse, _ = visit(lambda q: [f"error=access_denied&state={q['state']}"])
    fails("error.drive_denied", ask, browse, FakeGoogle())
    google = FakeGoogle()
    google.scope = "openid"
    browse, _ = visit(lambda q: [f"code=c&state={q['state']}"])
    fails("error.drive_denied", ask, browse, google)


def test_authorization_abandoned():
    fails("error.drive_timeout", ask, lambda url: None, FakeGoogle(), 0.1)
    stop = threading.Event()
    stop.set()
    fails("error.drive_cancelled", ask, lambda url: None, FakeGoogle(), 5, stop)
