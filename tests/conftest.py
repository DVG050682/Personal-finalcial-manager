import os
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


@pytest.fixture
def app(tmp_path):
    a = App(DataPaths(tmp_path / "datos ñ 中"))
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
