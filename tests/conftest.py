import os
import shutil
from datetime import date
from decimal import Decimal

import keyring
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from pfm.core.enums import AccountType, Origin, Ownership, TransactionType
from pfm.core.paths import DataPaths
from pfm.db.models import Transaction
from pfm.services.app import App


@pytest.fixture(autouse=True)
def vault(monkeypatch):
    """Sustituye al Administrador de credenciales: las pruebas no leen ni escriben claves de verdad."""
    saved = {}
    monkeypatch.setattr(keyring, "get_password", lambda service, name: saved.get(name))
    monkeypatch.setattr(keyring, "set_password", lambda service, name, value: saved.update({name: value}))
    monkeypatch.setattr(keyring, "delete_password", lambda service, name: saved.pop(name, None))
    return saved


@pytest.fixture(scope="session")
def fresh_database(tmp_path_factory):
    """Una base recién creada. Copiarla es mucho más rápido que migrar en cada prueba."""
    a = App(DataPaths(tmp_path_factory.mktemp("plantilla")))
    a.open()
    a.backups.export(a.paths.root / "copia.sqlite")
    a.close()
    return a.paths.root / "copia.sqlite"


@pytest.fixture
def app(tmp_path, fresh_database):
    a = App(DataPaths(tmp_path / "datos ñ 中"))
    a.paths.create()
    shutil.copy(fresh_database, a.paths.database)
    with pytest.MonkeyPatch.context() as m:
        m.setattr(a.backups, "daily", lambda keep: None)  # en un primer arranque no hay copia diaria
        a.open()
    yield a
    a.close()


@pytest.fixture
def account_id(app):
    ana = app.people.save_user("Ana")
    return app.people.save_account(name="Nómina", type=AccountType.CHECKING, currency="EUR", holder_ids=[ana],
                                   bank="Banco Uno")


def movement(account_id, amount="-12.34", **values):
    data = dict(operation_date=date(2026, 1, 5), original_concept="CAFE", normalized_concept="CAFE",
                amount=Decimal(amount), currency="EUR", account_id=account_id, ownership=Ownership.JOINT,
                type=TransactionType.EXPENSE, origin=Origin.IMPORTED, fingerprint="f")
    return Transaction(**data | values)
