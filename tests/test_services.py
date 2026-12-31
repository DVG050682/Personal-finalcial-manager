import pytest
from conftest import movement

from pfm.core.enums import AccountType, CardType
from pfm.core.errors import AppError
from pfm.db.models import Account, User
from pfm.db.seed import CATEGORIES, LANGUAGES

IBAN = "ES91 2100 0418 4502 0005 1332"


def fails(key, call, *args, **kwargs):
    with pytest.raises(AppError) as e:
        call(*args, **kwargs)
    assert e.value.key == key


def test_users(app):
    ana = app.people.save_user("  Ana   María ")
    assert app.people.users()[0].name == "Ana María"
    fails("error.name_taken", app.people.save_user, "ANA MARÍA")
    fails("error.name_required", app.people.save_user, "  ")
    fails("error.not_found", app.people.save_user, "X", 99)
    app.people.save_user("Ana", ana)
    app.people.set_active(User, ana, False)
    assert app.people.users(only_active=True) == [] and app.people.users()[0].name == "Ana"


def test_accounts(app):
    ana, luis = app.people.save_user("Ana"), app.people.save_user("Luis")
    base = dict(type=AccountType.CHECKING, currency="EUR", holder_ids=[ana], bank="Banco Uno")
    joint = app.people.save_account(name="Conjunta", iban=IBAN, **base | {"holder_ids": [luis, ana, ana]})
    saved = app.people.accounts()[0]
    assert ([h.name for h in saved.holders], saved.bank.name, saved.iban_last4) == (["Ana", "Luis"], "Banco Uno", "1332")
    fails("error.iban_taken", app.people.save_account, name="Otra", iban=IBAN, **base)
    fails("error.iban_invalid", app.people.save_account, name="Otra", iban="ES00", **base)
    fails("error.holder_required", app.people.save_account, name="Otra", **base | {"holder_ids": []})
    fails("error.bank_required", app.people.save_account, name="Otra", **base | {"bank": " "})
    fails("error.currency_unknown", app.people.save_account, name="Otra", **base | {"currency": "XXX"})
    assert len(app.people.accounts()) == 1  # los errores no dejan nada a medias
    app.people.save_account(name="Efectivo", **base | {"type": "cash", "bank": ""})
    app.people.save_account(name="Conjunta 2", account_id=joint, **base | {"bank": "banco uno"})
    assert app.people.accounts()[0].iban_last4 == "1332"  # IBAN vacío: se conserva
    assert [b.name for b in app.people.banks()] == ["Banco Uno"]


def test_full_iban_is_never_stored(app):
    ana = app.people.save_user("Ana")
    app.people.save_account(name="A", type=AccountType.CHECKING, currency="EUR", holder_ids=[ana], bank="B", iban=IBAN)
    app.close()
    assert b"9121000418450200051332" not in app.paths.database.read_bytes()


def test_currency_is_fixed_once_there_are_movements(app, account_id):
    data = dict(name="Nómina", type=AccountType.CHECKING, holder_ids=[1], bank="Banco Uno", account_id=account_id)
    app.people.save_account(currency="USD", **data)
    app.people.save_account(currency="EUR", **data)
    with app.db.session() as s:
        s.add(movement(account_id))
    fails("error.currency_in_use", app.people.save_account, currency="USD", **data)


def test_cards(app, account_id):
    base = dict(type=CardType.CREDIT, account_id=account_id, holder_id=1)
    card = app.people.save_card(name="Visa", last4="1234", **base)
    assert (app.people.cards()[0].bank.name, app.people.cards()[0].holder.name) == ("Banco Uno", "Ana")
    for bad in ("123", "12345", "abcd", "4111111111111111"):
        fails("error.last4_invalid", app.people.save_card, name="Otra", last4=bad, **base)
    fails("error.not_found", app.people.save_card, name="Otra", **base | {"account_id": 99})
    app.people.save_card(name="Visa Oro", card_id=card, **base)
    assert [(c.name, c.last4) for c in app.people.cards()] == [("Visa Oro", None)]
    app.people.set_active(Account, account_id, False)
    assert app.people.accounts(only_active=True) == []


def test_settings_persist(app):
    assert app.settings.get("currency") == "EUR" and not app.settings.is_set("currency")
    app.settings.set("currency", "CNY")
    app.settings.set("currency", "USD")
    app.close(), app.open()
    assert app.settings.get("currency") == "USD"
    for key, bad in (("language", "fr"), ("currency", "XXX"), ("backup_keep", 0), ("backup_keep", True)):
        fails("error.setting_invalid", app.settings.set, key, bad)


@pytest.mark.parametrize("language", LANGUAGES)
def test_categories(app, language):
    tree = app.categories.tree(language)
    assert [(c.code, len(c.children)) for c in tree] == [(c[0], len(c[4])) for c in CATEGORIES]
    for nodes in [tree, *(c.children for c in tree)]:
        names = [n.name for n in nodes]
        assert len(set(names)) == len(names) and all(names)
    assert {"es": "Vivienda", "en": "Housing", "zh": "住房"}[language] == tree[0].name


def test_seed_runs_once(app):
    before = app.categories.tree("es")
    app.close(), app.open()
    assert app.categories.tree("es") == before
