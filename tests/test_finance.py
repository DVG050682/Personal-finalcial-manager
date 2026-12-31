"""Cálculo puro."""
from datetime import date
from decimal import Decimal as D

import pytest

from pfm.finance.links import Item, find_card_payments, find_refunds, find_transfers, guess_type
from pfm.finance.periods import add_months, next_month, occurrences, prorate, split
from pfm.finance.recurring import Due, Payment, match, suggest
from pfm.finance.totals import Basis, Flow, Movement, Scope, by_month, facts, group, totals


def test_annual_rent_is_spread():
    months = prorate(D(12000), date(2026, 1, 1), date(2026, 12, 31))
    assert months == {(2026, m): D(1000) for m in range(1, 13)}


@pytest.mark.parametrize("amount, start, end", [
    ("100", (2026, 1, 1), (2026, 3, 31)), ("0.05", (2026, 1, 1), (2026, 12, 31)), ("-99.99", (2026, 3, 15), (2027, 3, 14)),
    ("100", (2026, 1, 20), (2026, 3, 3)), ("12.3456", (2026, 1, 31), (2026, 2, 27)), ("7", (2026, 5, 5), (2026, 5, 5))])
def test_proration_never_loses_a_cent(amount, start, end):
    assert sum(prorate(D(amount), date(*start), date(*end)).values()) == D(amount)


def test_proration_details():
    crossing = prorate(D(1200), date(2026, 3, 15), date(2027, 3, 14))
    assert list(crossing)[0] == (2026, 3) and list(crossing)[-1] == (2027, 2) and set(crossing.values()) == {D(100)}
    by_days = prorate(D(100), date(2026, 1, 22), date(2026, 2, 10))
    assert by_days == {(2026, 1): D(50), (2026, 2): D(50)}
    assert split(D(100), [1, 1, 1]) == [D("33.33"), D("33.34"), D("33.33")]
    assert split(D(1000), [1, 1, 1], 0) == [D(333), D(334), D(333)]  # yenes


def test_dates():
    assert add_months(date(2028, 1, 31), 1) == date(2028, 2, 29) and next_month((2026, 12)) == (2027, 1)
    days = [d for d, _ in occurrences(date(2026, 1, 31), "month", 1, date(2026, 4, 30))]
    assert days == [date(2026, 1, 31), date(2026, 2, 28), date(2026, 3, 31), date(2026, 4, 30)]
    assert next(occurrences(date(2026, 3, 1), "year", 1, date(2027, 1, 1))) == (date(2026, 3, 1), date(2027, 2, 28))
    assert len(list(occurrences(date(2026, 1, 1), "week", 2, date(2026, 12, 31), date(2026, 2, 1)))) == 3


def move(n, amount, type_="expense", day=date(2026, 1, 5), **extra):
    return Movement(n, day, D(amount), type_, 1, **extra)


def test_what_counts():
    items = [move(1, "-100"), move(2, "30", "refund"), move(3, "2000", "income"), move(4, "-500", "transfer"),
             move(5, "500", "transfer"), move(6, "-300", "card_payment"), move(7, "-60", "cash_withdrawal"),
             move(8, "60", "cash_withdrawal"), move(9, "-200", "savings"), move(10, "200", "savings", to_savings=True, linked=True),
             move(11, "50", "savings", to_savings=True)]
    t = totals(facts(items))
    assert (t.income, t.expense, t.balance, t.saved, t.cash) == (D(2000), D(70), D(1930), D(250), D(60))
    assert t.rate == D("96.5") and totals([]).rate is None


def test_real_and_normalized():
    rent = move(1, "-12000", category_id=7, accrual=(date(2026, 1, 1), date(2026, 12, 31)))
    real, normal = facts([rent]), facts([rent], basis=Basis.NORMALIZED)
    assert by_month(real)[2026, 1].expense == D(12000) and (2026, 2) not in by_month(real)
    assert {t.expense for t in by_month(normal).values()} == {D(1000)} and len(by_month(normal)) == 12
    assert totals(real).expense == totals(normal).expense
    assert group(normal, lambda f: f.category_id) == {7: D(12000)}


def test_family_split():
    ana, luis = 1, 2
    items = [move(1, "-100", ownership="shared", shares=((ana, D(70)), (luis, D(30)))),
             move(2, "-0.01", ownership="joint", shares=((ana, D(1)), (luis, D(1)))),
             move(3, "-10", ownership="individual", shares=((ana, D(1)),))]
    each = [totals(facts(items, Scope(user))).expense for user in (ana, luis)]
    assert each[0] >= D(80) and sum(each) == totals(facts(items)).expense == D("110.01")
    assert totals(facts(items, Scope(joint=True))).expense == D("100.01")


@pytest.mark.parametrize("concept, amount, card, expected", [
    ("REINTEGRO CAJERO 123", -50, False, "cash_withdrawal"), ("COMISION CAJERO", -2, False, "expense"),
    ("DEVOLUCION ZARA", 20, False, "refund"), ("DEVOLUCION AEAT RENTA", 300, False, "income"), ("NOMINA", 9, False, "income"),
    ("ZARA", 20, True, "refund"), ("PAGO RECIBO ANTERIOR", 300, True, "card_payment"), ("BAR", -3, True, "expense")])
def test_guess_type(concept, amount, card, expected):
    assert guess_type(concept, D(amount), card) == expected


def item(n, amount, concept="TRANSFERENCIA", account=1, day=5, kind="checking", type_=None, **extra):
    return Item(n, date(2026, 1, day), D(amount), "EUR", account, kind, concept, extra.pop("key", concept),
                type_ or ("expense" if D(amount) < 0 else "income"), **extra)


def test_transfers():
    link, = find_transfers([item(1, -500), item(2, 500, "TRASPASO", 2, 7, "savings")])
    assert (link.kind, link.out_id, link.in_id, link.sure) == ("savings", 1, 2, True)
    assert not find_transfers([item(1, -500), item(2, 500, "TRASPASO", 1)])  # misma cuenta
    assert not find_transfers([item(1, -500), item(2, 500, "TRASPASO", 2, 9)])  # cuatro días
    assert not find_transfers([item(1, -500), item(2, 500, account=2)], {(1, 2)})  # ya rechazado
    assert not find_transfers([item(1, -500, "MERCADONA", settled=True), item(2, 500, account=2)])
    # Sin pistas en ambos lados, o con dos posibles, solo se propone.
    assert not find_transfers([item(1, -50, "BAR"), item(2, 50, account=2)])[0].sure
    doubtful = find_transfers([item(1, -50), item(2, 50, account=2), item(3, 50, account=3, day=6)])
    assert [(x.in_id, x.sure) for x in doubtful] == [(2, False)]


def test_card_payments():
    cards = {9: (1, "1234")}
    charge, buy = item(1, -300, "RECIBO TARJETA 1234", day=31), item(2, -300, "ZARA", card_id=9)
    assert [(x.card_id, x.sure) for x in find_card_payments([charge, buy], cards)] == [(9, True)]
    assert [x.sure for x in find_card_payments([charge], cards)] == [False]  # sin sus compras, no se descarta el gasto
    assert not find_card_payments([charge, buy], {9: (2, "1234")})
    shop = item(1, -9, "PAGO TARJETA 1234 BAR PEPE")
    assert [x.sure for x in find_card_payments([shop, buy], cards)] == [False]
    assert not find_card_payments([item(1, -9, "PAGO CON TARJETA 1234 BAR"), buy], cards)


def test_refunds():
    buy, other = item(1, -40, "ZARA", key="ZARA"), item(2, -60, "ZARA", key="ZARA", day=6)
    back = item(3, 40, "DEVOLUCION ZARA", day=20, type_="refund")
    assert [(x.out_id, x.sure) for x in find_refunds([buy, other, back])] == [(1, True)]
    assert not find_refunds([item(1, -30, "ZARA", key="ZARA"), back])  # mayor que la compra
    assert not find_refunds([item(1, -40, "MANGO", key="MANGO"), back])


def pay(n, day, amount, concept="NETFLIX", **extra):
    return Payment(n, day, D(amount), "EUR", concept, concept, 1, **extra)


def test_suggestions():
    monthly = [pay(n, date(2026, n, 3), "12.99") for n in range(1, 6)]
    light = [pay(10 + n, date(2026, n, 20), 50 + n, "ENDESA") for n in range(1, 6)]
    bar = [pay(20 + n, date(2026, 5, n), 3, "BAR") for n in (1, 2, 9, 20)]
    found = suggest([*monthly, *light, *bar], date(2026, 6, 1))
    assert [(s.concept, s.unit, s.interval, s.estimate) for s in found] == [
        ("ENDESA", "month", 1, True), ("NETFLIX", "month", 1, False)]
    assert not suggest(monthly, date(2026, 12, 1))  # ya no se paga
    assert suggest([pay(1, date(2025, 1, 9), 300), pay(2, date(2026, 1, 9), 310)], date(2026, 2, 1))[0].unit == "year"


def test_matching():
    due = Due(date(2026, 2, 3), D("12.99"), "EUR", "NETFLIX")
    assert match(due, [pay(1, date(2026, 2, 5), "12.99", "NETFLIX.COM 33"), pay(2, date(2026, 2, 3), "12.99", "BAR")]).id == 1
    assert match(due, [pay(1, date(2026, 2, 5), "15.99")]) is None  # otro importe: lo decide el usuario
    assert match(due, [pay(1, date(2026, 2, 5), "12.99"), pay(2, date(2026, 2, 6), "12.99")]) is None
    assert group(facts([move(1, "-1")]), lambda f: f.month, Flow.INCOME) == {}
