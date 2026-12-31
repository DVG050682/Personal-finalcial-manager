"""Movimientos manuales, vínculos, recurrentes y totales sobre la base de datos."""
from datetime import date, timedelta
from decimal import Decimal as D

import pytest
from conftest import movement
from test_classification import category
from test_importing import HEADER
from test_imports import bank, fails  # noqa: F401

from pfm.core.enums import LinkStatus, Ownership, TransactionType
from pfm.db.models import ScheduledPayment, Transaction
from pfm.finance.totals import Basis, Scope, by_month, totals
from pfm.importing.values import normalize
from pfm.services.movements import MovementData
from pfm.services.recurring import RecurringData

EXPENSE, INCOME = TransactionType.EXPENSE, TransactionType.INCOME


def data(account_id, amount="-10", concept="Pan", day=date(2026, 3, 1), type_=EXPENSE, **extra):
    return MovementData(day, concept, D(amount), account_id, type_, **extra)


def put(app, account_id, concept, amount, day, **extra):
    with app.db.session() as s:
        t = movement(account_id, amount, original_concept=concept, normalized_concept=normalize(concept), operation_date=day,
                     **{"type": "expense" if D(amount) < 0 else "income"} | extra)
        s.add(t)
        s.flush()
        return t.id


def get(app, n):
    with app.db.session() as s:
        return s.get(Transaction, n)


def total(app, scope=Scope(), basis=Basis.REAL):
    return totals(app.finance.ledger().facts(scope, basis))


def test_manual_movement(app, account_id):
    food = category(app, "food.supermarket")
    n = app.movements.save(data(account_id, category_id=food, accrual=(date(2026, 3, 1), date(2026, 4, 30)), notes=" hola "))
    t = get(app, n)
    assert (t.origin, t.currency, t.amount, t.classification_status, t.notes) == ("manual", "EUR", D(-10), "user", "hola")
    app.movements.save(data(account_id, "-12.5", category_id=food), n)
    assert get(app, n).amount == D("-12.5") and get(app, n).accrual_start is None
    save = app.movements.save
    fails("error.concept_required", save, data(account_id, concept=" "))
    fails("error.amount_invalid", save, data(account_id, "-1.234"))
    fails("error.amount_invalid", save, data(account_id, "0"))
    fails("error.type_sign", save, data(account_id, "10"))
    fails("error.category_kind", save, data(account_id, category_id=category(app, "income.salary")))
    fails("error.period_order", save, data(account_id, accrual=(date(2026, 4, 1), date(2026, 3, 1))))
    fails("error.shares_total", save, data(account_id, ownership=Ownership.SHARED, shares={1: D(60)}))
    fails("error.person_required", save, data(account_id, ownership=Ownership.INDIVIDUAL))


def test_imported_facts_do_not_change(app, account_id):
    n = put(app, account_id, "BAR", "-5", date(2026, 1, 5))
    app.movements.save(data(account_id, "-99", "Otro", category_id=category(app, "food.cafes")), n)
    t = get(app, n)
    assert (t.amount, t.original_concept, t.operation_date) == (D(-5), "BAR", date(2026, 1, 5)) and t.category_id


def test_void_and_recover(app, account_id):
    n = put(app, account_id, "BAR", "-5", date(2026, 1, 5))
    app.movements.void([n])
    assert app.movements.search() == [] and total(app).expense == 0
    assert [t.id for t in app.movements.search(voided=True)] == [n]
    app.movements.unvoid([n])
    assert total(app).expense == 5


def test_family(app, account_id):
    luis = app.people.save_user("Luis")
    joint = app.people.save_account(name="Común", type="checking", currency="EUR", holder_ids=[1, luis], bank="Uno")
    n = app.movements.save(data(joint, "-100", ownership=Ownership.SHARED, shares={1: D(75), luis: D(25)}))
    app.movements.save(data(joint, "-10.01"))
    app.movements.save(data(account_id, "-7", ownership=Ownership.INDIVIDUAL, user_id=luis))
    assert total(app).expense == D("117.01")  # el movimiento es uno: no se duplica
    ana, suyo = total(app, Scope(1)).expense, total(app, Scope(luis)).expense
    assert ana + suyo == D("117.01") and suyo - 25 - 7 in (D(5), D("5.01")) and total(app, Scope(joint=True)).expense == D("110.01")
    app.movements.set_owner([n], Ownership.INDIVIDUAL, 1)
    assert total(app, Scope(1)).expense == 100 + D("10.01") - (suyo - 32) and not get_shares(app, n)


def get_shares(app, n):
    return next(t for t in app.movements.search() if t.id == n).shares


def test_transfer_between_own_accounts(app, account_id):
    savings = app.people.save_account(name="Ahorro", type="savings", currency="EUR", holder_ids=[1], bank="Uno")
    out = put(app, account_id, "TRASPASO", "-500", date(2026, 1, 5))
    into = put(app, savings, "TRASPASO", "500", date(2026, 1, 6))
    bar = put(app, account_id, "BAR", "-50", date(2026, 1, 5))
    other = put(app, savings, "ABONO", "50", date(2026, 1, 5))
    assert app.links.detect() == {"confirmed": 1, "proposed": 1}
    assert app.links.detect() == {"confirmed": 0, "proposed": 0}
    t = total(app)
    assert (t.expense, t.income, t.saved) == (D(50), D(50), D(500))
    (link, first, second), = app.links.list()
    assert (first.id, second.id) == (bar, other)
    app.links.reject([link.id])
    assert app.links.detect() == {"confirmed": 0, "proposed": 0} and app.links.list() == []
    # Deshacer uno confirmado devuelve ambos a gasto e ingreso.
    app.links.reject([app.links.list(LinkStatus.CONFIRMED)[0][0].id])
    assert (get(app, out).type, get(app, into).type) == (EXPENSE, INCOME) and total(app).expense == 550
    app.links.link(into, out)
    assert get(app, out).type == "savings"
    fails("error.already_linked", app.links.link, out, into)
    fails("error.link_pair", app.links.link, out, bar)
    app.movements.set_type([out], EXPENSE)  # cambiarlo a mano también rompe el vínculo
    assert not app.links.list(LinkStatus.CONFIRMED) and get(app, into).type == INCOME


def test_card_payment_does_not_count_twice(bank):  # noqa: F811
    charge = [[date(2026, 2, 5), None, "RECIBO TARJETA 1234", -80.0]]
    bank.load(bank.file(charge, HEADER[:4]))
    assert total(bank.app).expense == 80 and len(bank.app.links.list()) == 1  # sin las compras, sigue siendo el gasto
    shop = [[date(2026, 1, 9), None, "ZARA", -90.0], [date(2026, 1, 20), None, "DEVOLUCION ZARA", 10.0]]
    bank.load(bank.file(shop, HEADER[:4], iban="-"), card=bank.card)
    assert total(bank.app).expense == 80 and bank.app.links.list(LinkStatus.CONFIRMED)[0][0].kind == "card_payment"
    refund = next(t for t in bank.stored() if t.amount == 10)
    assert refund.type == "refund"


def test_refund_takes_the_category(app, account_id):
    clothes = category(app, "shopping.clothing")
    buy = put(app, account_id, "TIENDA ROJA", "-40", date(2026, 1, 5), category_id=clothes, classification_status="user")
    back = put(app, account_id, "DEVOLUCION TIENDA ROJA", "40", date(2026, 1, 25), type="refund")
    assert app.links.detect()["confirmed"] == 1
    assert get(app, back).category_id == clothes and total(app).expense == 0 and get(app, buy).type == EXPENSE


def test_other_currencies_need_a_rate(app, account_id):
    dollars = app.people.save_account(name="USD", type="checking", currency="USD", holder_ids=[1], bank="Uno")
    put(app, dollars, "SHOP", "-10", date(2026, 2, 1), currency="USD")
    ledger = app.finance.ledger()
    assert ledger.unconverted == {"USD": 1} and ledger.movements == []
    app.rates.save(date(2026, 1, 1), "USD", D("0.90"))
    app.rates.save(date(2026, 3, 1), "USD", D("0.95"))
    assert total(app).expense == D(9) and app.finance.ledger().unconverted == {}
    fails("error.currency_unknown", app.rates.save, date(2026, 1, 1), "EUR", D(1))
    app.rates.delete(date(2026, 1, 1), "USD", "EUR")
    assert total(app).expense == D("9.5")


# --- recurrentes -----------------------------------------------------------------------------
TODAY = date(2026, 6, 15)


def rent(**extra):
    return RecurringData(**{"concept": "Alquiler", "amount": D(12000), "currency": "EUR", "unit": "year",
                            "first": date(2026, 1, 10), "prorate": True} | extra)


def scheduled(app):
    with app.db.session() as s:
        return s.query(ScheduledPayment).order_by(ScheduledPayment.due_date).all()


def test_annual_rent(app, account_id):
    n = put(app, account_id, "TRANSF ALQUILER PISO", "-12000", date(2026, 1, 12))
    app.recurring.save(rent(category_id=category(app, "housing.rent")), today=TODAY)
    first, following = scheduled(app)
    assert (first.status, first.transaction_id, following.status, following.due_date) == ("paid", n, "forecast", date(2027, 1, 10))
    normal = by_month(app.finance.ledger().facts(basis=Basis.NORMALIZED))
    assert len(normal) == 12 and {t.expense for t in normal.values()} == {D(1000)}
    assert by_month(app.finance.ledger().facts())[2026, 1].expense == 12000 == total(app).expense  # lo previsto no suma
    assert get(app, n).category_id == category(app, "housing.rent")
    app.movements.void([n])
    assert scheduled(app)[0].status == "pending"


def test_changes_only_touch_the_future(app, account_id):
    put(app, account_id, "NETFLIX", "-12.99", date(2026, 6, 3))
    plan = rent(concept="Netflix", amount=D("12.99"), unit="month", first=date(2026, 6, 3), prorate=False)
    n = app.recurring.save(plan, today=TODAY)
    assert len(scheduled(app)) == 14 and app.recurring.sync(TODAY) == 0
    plan.amount = D("14.99")
    app.recurring.save(plan, n, today=TODAY)
    assert [p.expected_amount for p in scheduled(app)] == [D("12.99")] + [D("14.99")] * 13
    put(app, account_id, "NETFLIX.COM", "-14.99", date(2026, 7, 4))
    assert app.recurring.sync(date(2026, 7, 5)) == 1
    app.recurring.set_active(n, False, TODAY)
    assert [p.status for p in scheduled(app)] == ["paid", "paid"]


def test_new_recurring_is_not_overdue_for_years(app):
    app.recurring.save(rent(unit="month", first=date(2020, 1, 1), end=date(2026, 8, 31)), today=TODAY)
    assert [p.due_date for p in scheduled(app)] == [date(2026, 7, 1), date(2026, 8, 1)]


def test_suggestions(app, account_id):
    for n in range(5):
        put(app, account_id, f"SPOTIFY {n}", "-10.99", date(2026, 2, 3) + timedelta(days=30 * n))
    found, = app.recurring.suggestions(TODAY)
    assert (found.unit, found.amount, found.count) == ("month", D("10.99"), 5)
    app.recurring.save(rent(concept="Spotify", amount=found.amount, unit="month", first=found.last.day), today=TODAY)
    assert app.recurring.suggestions(TODAY) == []


def test_pay_by_hand(app, account_id):
    app.recurring.save(rent(concept="Seguro", amount=D(300), first=date(2026, 6, 20)), today=TODAY)
    n = put(app, account_id, "MAPFRE", "-330", date(2026, 6, 22))
    payment = scheduled(app)[0]
    assert app.recurring.sync(TODAY) == 0  # otro nombre y otro importe: no se adivina
    assert [t.id for t in app.recurring.options(payment.id)] == [n]
    app.recurring.pay(payment.id, n)
    fails("error.already_linked", app.recurring.pay, scheduled(app)[1].id, n)
    assert scheduled(app)[0].status == "paid" and get(app, n).accrual_end == date(2027, 6, 19)


@pytest.mark.parametrize("bad, key", [({"amount": D(0)}, "error.amount_invalid"), ({"concept": " "}, "error.concept_required"),
                                      ({"end": date(2020, 1, 1)}, "error.period_order")])
def test_invalid_recurring(app, bad, key):
    fails(key, app.recurring.save, rent(**bad))


def test_rule_category_does_not_hide_a_transfer(app, account_id):
    """«TRASPASO DE NOMINA» encaja con la regla de las nóminas, pero no es un ingreso."""
    savings = app.people.save_account(name="Ahorro", type="savings", currency="EUR", holder_ids=[1], bank="Uno")
    put(app, account_id, "TRASPASO A AHORRO", "-200", date(2026, 3, 5))
    put(app, savings, "TRASPASO DE NOMINA", "200", date(2026, 3, 6))
    put(app, account_id, "MERCADONA", "-30", date(2026, 3, 5))
    put(app, savings, "NOMINA", "30", date(2026, 3, 5))  # esto sí es una nómina, aunque coincida el importe
    app.classification.classify_pending()
    assert app.links.detect() == {"confirmed": 1, "proposed": 0}
    t = total(app)
    assert (t.income, t.expense, t.saved) == (D(30), D(30), D(200))
