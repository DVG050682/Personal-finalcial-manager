"""Comparador, establecimientos, estadísticas, presupuestos y calendario."""
from datetime import date, timedelta
from decimal import Decimal as D

import pytest
from test_classification import category
from test_imports import fails
from test_ledger import get, put, rent, scheduled, total

from pfm.finance.analysis import compare, equivalent_months, statistics, usage
from pfm.finance.budgets import BudgetState
from pfm.finance.totals import Basis
from pfm.services.calendar import state


@pytest.fixture
def two_years(app, account_id):
    """2025 completo y 2026 hasta marzo. Gasolina: 100 al mes en 2025 y 120 en 2026."""
    fuel, food = category(app, "transport.fuel"), category(app, "food.supermarket")
    for year, months, price in ((2025, 12, "-100"), (2026, 3, "-120")):
        for m in range(1, months + 1):
            put(app, account_id, "REPSOL", price, date(year, m, 5), category_id=fuel, classification_status="user")
            put(app, account_id, "NOMINA", "1000", date(year, m, 1))
    put(app, account_id, "MERCADONA", "-50", date(2026, 2, 5), category_id=food, classification_status="user")
    put(app, account_id, "DEVOLUCION MERCADONA", "20", date(2026, 2, 9), category_id=food, type="refund")
    return app


def run(app, months=None, **kw):
    s = app.finance.snapshot("es")
    facts = s.ledger.facts(**kw)
    chosen = {} if months is None else {"months": months(s.active)}
    return s, compare(facts, s.active, 2025, 2026, s.parents, recurring=s.recurring, **chosen)


def test_partial_years_are_reported(two_years):
    s, c = run(two_years)
    assert c.partial and c.missing == {2025: [], 2026: list(range(4, 13))} and s.years == [2026, 2025]
    totals = {x.key: (x.before, x.now) for x in c.totals}
    assert totals["expense"] == (D(1200), D(390)) and totals["income"] == (D(12000), D(3000))


def test_equivalent_months(two_years):
    s, c = run(two_years, lambda active: equivalent_months(active, 2025, 2026))
    assert c.months == (1, 2, 3) and not c.partial
    fuel = next(x for x in c.by_subcategory if s.names[x.key] == "Gasolina")
    assert (fuel.before, fuel.now, fuel.change, fuel.percent) == (D(300), D(360), D(60), D(20))
    food = next(x for x in c.by_category if s.names[x.key] == "Alimentación")
    assert (food.before, food.now, food.percent) == (0, D(30), None)
    assert [x.now for x in c.by_month] == [D(120), D(150), D(120)]
    assert sum(x.now for x in c.by_category) == sum(x.now for x in c.by_subcategory) == D(390)


def test_recurring_part(app, account_id):
    put(app, account_id, "ALQUILER", "-12000", date(2026, 1, 10))
    put(app, account_id, "BAR", "-10", date(2026, 1, 10))
    app.recurring.save(rent(), today=date(2026, 6, 15))
    _, c = run(app)
    assert {x.key: x.now for x in c.totals if x.key in ("recurring", "variable")} == {"recurring": D(12000), "variable": D(10)}


def test_usage_and_statistics(two_years):
    s = two_years.finance.snapshot("es")
    facts = s.ledger.facts()
    found = usage(facts, lambda f: f.category_id)
    food = found[category(two_years, "food.supermarket"), 2026]
    assert (food.total, food.count, food.average) == (D(30), 1, D(30))  # la devolución no es una compra
    fuel = found[category(two_years, "transport.fuel"), 2025]
    assert (fuel.total, fuel.count, fuel.months[12]) == (D(1200), 12, D(100))
    stats = statistics(facts, s.active, 2026)
    assert (stats.months, stats.average_expense, stats.highest, stats.lowest) == (3, D(130), (2, D(150)), (1, D(120)))
    assert statistics(facts, s.active, 1999).highest is None


# --- presupuestos ----------------------------------------------------------------------------
def states(app, year, month, **kw):
    s = app.finance.snapshot("es")
    return app.budgets.states(s.ledger, year, month, s.parents, **kw)


def test_budget_and_alerts(two_years):
    app = two_years
    app.budgets.save(category(app, "transport"), None, "monthly", D(150), today=date(2026, 1, 9))
    app.budgets.save(None, None, "annual", D(400), today=date(2026, 1, 9))
    month, year = states(app, 2026, 2)
    assert (month.spent, month.remaining, month.used, month.alert) == (D(120), D(30), D(80), 70)  # incluye subcategorías
    assert (year.spent, year.alert) == (D(390), 90)
    assert BudgetState(1, None, None, "monthly", D(0), D(1)).alert == 100
    assert states(app, 2025, 5) == []


def test_changing_a_budget_keeps_history(two_years):
    app = two_years
    fuel = category(app, "transport.fuel")
    first = app.budgets.save(fuel, None, "monthly", D(100), today=date(2026, 1, 9))
    assert app.budgets.save(fuel, None, "monthly", D(110), today=date(2026, 1, 20)) == first  # mismo mes: se corrige
    app.budgets.save(fuel, None, "monthly", D(200), alerts=(50,), today=date(2026, 3, 1))
    assert [states(app, 2026, m)[0].amount for m in (1, 2, 3)] == [D(110), D(110), D(200)]
    assert states(app, 2026, 3)[0].alert == 50
    app.budgets.retire(states(app, 2026, 3)[0].budget_id, today=date(2026, 4, 2))
    assert states(app, 2026, 4) == [] and len(states(app, 2026, 3)) == 1
    fails("error.amount_invalid", app.budgets.save, fuel, None, "monthly", D(-1))
    fails("error.category_kind", app.budgets.save, category(app, "income.salary"), None, "monthly", D(1))


def test_individual_budget_uses_the_persons_part(app, account_id):
    luis = app.people.save_user("Luis")
    put(app, account_id, "BAR", "-100", date(2026, 1, 5))  # conjunto: la mitad de cada uno
    app.budgets.save(None, luis, "monthly", D(100), today=date(2026, 1, 1))
    assert states(app, 2026, 1)[0].spent == D(50)


def test_normalized_budget(app, account_id):
    put(app, account_id, "ALQUILER", "-12000", date(2026, 1, 5), accrual_start=date(2026, 1, 1), accrual_end=date(2026, 12, 31))
    app.budgets.save(None, None, "monthly", D(1100), today=date(2026, 1, 1))
    assert states(app, 2026, 1)[0].spent == 12000 and states(app, 2026, 7, basis=Basis.NORMALIZED)[0].spent == 1000


# --- calendario ------------------------------------------------------------------------------
def test_calendar(app, account_id):
    today, cal = date.today(), app.calendar
    late = cal.save("Dentista", today - timedelta(days=3), D(80), "EUR")
    soon = cal.save("Seguro", today + timedelta(days=20), D(300), "EUR")
    cal.save("IBI", today + timedelta(days=80), D(400), "EUR")
    cal.save("Hotel", today + timedelta(days=200), D(500), "USD")
    assert [state(p, today).value for p in cal.list(None)] == ["overdue", "pending", "forecast", "forecast"]
    assert len(cal.list(30)) == 2 and cal.expected() == {30: {"EUR": D(380)}, 60: {"EUR": D(380)}, 90: {"EUR": D(780)}}
    assert total(app).expense == 0  # previsto no es gastado

    cal.pay_by_hand(soon, today, D(310), account_id)
    assert total(app).expense == 310 and len(cal.list(30)) == 1
    fails("error.payment_closed", cal.pay_by_hand, soon, today, D(1), account_id)
    fails("error.payment_closed", cal.set_cancelled, soon, True)
    cal.unpay(soon)
    assert total(app).expense == 310 and len(cal.list(30)) == 2
    cal.set_cancelled(late, True)
    assert [p.id for p in cal.list(30)] == [soon] and len(cal.list(None, closed=True)) == 4
    fails("error.concept_required", cal.save, " ", today, D(1), "EUR")
    fails("error.period_order", cal.save, "X", today, D(1), "EUR", None, None, (today, today - timedelta(days=1)))


def test_one_off_payment_is_matched(app, account_id):
    today = date.today()
    app.calendar.save("Taller Pepe", today, D(200), "EUR", category(app, "transport.maintenance"))
    n = put(app, account_id, "COMPRA TARJ TALLER PEPE 12", "-200", today)
    assert app.recurring.sync() == 1 and get(app, n).category_id and scheduled(app)[0].status == "paid"


def test_changing_one_forecast(app, account_id):
    today = date.today()
    app.recurring.save(rent(unit="month", first=today + timedelta(days=5), amount=D(50), prorate=False))
    first, second = app.calendar.list(40)[:2] if len(app.calendar.list(40)) > 1 else app.calendar.list(70)[:2]
    app.calendar.save(first.concept, first.due_date, D(55), "EUR", payment_id=first.id)
    fails("error.payment_date", lambda: app.calendar.save("x", today, D(55), "EUR", payment_id=first.id))
    app.recurring.sync()
    assert [p.expected_amount for p in app.calendar.list(70)[:2]] == [D(55), D(50)]
