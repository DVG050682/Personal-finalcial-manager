"""El panel: que las cifras sean las del motor y que los filtros hagan lo que dicen."""
from datetime import date
from decimal import Decimal as D

import pytest
from PySide6.QtCore import QEvent, QPointF, Qt
from PySide6.QtGui import QMouseEvent
from test_analysis import two_years  # noqa: F401
from test_classification import category
from test_ledger import put
from test_ui import go, shown, window  # noqa: F401

from pfm.ui.common import format_amount
from pfm.ui.dashboard.charts import ticks
from pfm.ui.dashboard.page import TOP, top_bars
from pfm.ui.main_window import MainWindow


@pytest.fixture
def page(two_years, window):  # noqa: F811
    return go(window, "dashboard")


def tiles(page, name):
    return [page.tiles[name, t].figure.text() for t in ("expense", "income", "balance", "normalized")]


def bars(card):
    return [(b.name, b.value) for b in card.chart.bars]


def test_opens_on_last_month_with_data(page):
    assert (page.month.currentData(), page.year.currentData()) == (3, 2026)
    assert tiles(page, "month") == ["120,00", "1.000,00", "880,00", "120,00"]
    assert tiles(page, "year") == ["390,00", "3.000,00", "2.610,00", "390,00"]
    assert page.tiles["month", "expense"].note.text() == "+20 % frente a marzo de 2025"
    assert page.tiles["year", "expense"].note.text() == "+30 % frente a los mismos meses de 2025"


def test_months_without_data(page):
    income, expense = page.flow.chart.series
    assert expense.values == [D(120), D(150), D(120)] + [None] * 9 and income.values[0] == 1000
    page.flow.chart.clicked.emit(6)
    assert page.month.currentData() == 7 and tiles(page, "month")[0] == "—" and page.flow.chart.selected == 6
    assert page.categories.chart.isHidden() is False and not page.categories.empty.isHidden()


def test_clicking_a_category_drills_down(page, app):
    page.period.setCurrentIndex(1)
    page.show_data()
    assert bars(page.categories) == [("Transporte", D(360)), ("Alimentación", D(30))]
    page.categories.chart.clicked.emit(category(app, "transport"))
    assert bars(page.categories) == [("Gasolina", D(360))] and "Transporte" in page.flow.title.text()
    assert [s.values[1] for s in page.flow.chart.series] == [D(120)] and tiles(page, "year")[0] == "390,00"
    assert [s.values[1] for s in page.years.chart.series] == [D(100), D(120)]


def test_family_adds_up(page, app, account_id):
    luis = app.people.save_user("Luis")
    put(app, account_id, "DE LUIS", "-10.01", date(2026, 3, 9), ownership="individual", user_id=luis)
    page.refresh()
    ana, his = page.family.chart.bars
    assert ana.value == D(60) and his.value == D("70.01") and not page.family.isHidden()
    page.scope.setCurrentIndex(2)
    page.show_data()
    assert tiles(page, "month")[0] == "70,01" and page.family.isHidden()


def test_budgets_and_payments(page, app):
    app.budgets.save(category(app, "transport"), None, "monthly", D(100), today=date(2026, 1, 1))
    app.calendar.save("IBI", date.today(), D(410), "EUR")
    page.refresh()
    bar = page.budgets.chart.bars[0]
    assert bar.value == 120 and bar.text == "120,00 de 100,00 (120 %) · Superado"
    assert page.payment_table.item(0, 1).text() == "IBI" and page.payment_table.rowCount() == 1


def test_table_shows_the_same(page):
    page.flow.on_toggle()
    assert [page.flow.table.item(1, c).text() for c in range(3)] == ["Febrero", "1.000,00", "150,00"]
    assert page.flow.table.item(5, 1).text() == "—" and page.flow.switch.currentIndex() == 1


def test_paint_hover_and_click(page):
    page.resize(1000, 700)
    for card in (page.flow, page.years, page.categories):
        card.chart.resize(400, card.chart.height())
        assert not card.chart.grab().isNull()
        pos = QPointF(200, 20)
        card.chart.mouseMoveEvent(QMouseEvent(QEvent.Type.MouseMove, pos, pos, Qt.MouseButton.NoButton, Qt.MouseButton.NoButton,
                                              Qt.KeyboardModifier.NoModifier))
        assert card.chart.hover >= 0 and "<b>" in card.chart.tooltip(card.chart.hover)
        assert not card.chart.grab().isNull()


def test_names_are_not_html(page):
    page.categories.chart.bars[0].name = "<img src=x>"
    assert "<img" not in page.categories.chart.tooltip(0)


def test_rest_keeps_the_total(app):
    found = {n: D(n) for n in range(1, 12)} | {99: D(-4)}
    result = top_bars(found, {k: str(k) for k in found})
    assert len(result) == TOP + 1 and sum(b.value for b in result) == sum(found.values())
    assert result[0].text == format_amount(D(11))


@pytest.mark.parametrize("low, high", [(0, 0), (0, 0.03), (-350, 1200), (3, 999999), (-5, -1)])
def test_ticks(low, high):
    marks = ticks(low, high)
    assert marks[0] <= min(low, 0) and marks[-1] >= max(high, 0) and any(abs(m) < 1e-9 for m in marks) and 2 <= len(marks) <= 8


def test_start_page(window, two_years):  # noqa: F811
    assert window.stack.currentWidget() is window.pages["home"]
    assert not go(window, "dashboard").scroll.isHidden()
    other = MainWindow(two_years)
    assert other.stack.currentWidget() is other.pages["dashboard"]
    other.close()


def test_empty(window):  # noqa: F811
    empty = go(window, "dashboard")
    assert empty.scroll.isHidden() and not empty.none.isHidden()
