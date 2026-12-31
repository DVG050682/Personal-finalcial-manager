"""Movimientos, vínculos, recurrentes, análisis y cambio de moneda, en la ventana."""
from datetime import date, timedelta
from decimal import Decimal as D

from PySide6.QtCore import QDate
from PySide6.QtWidgets import QDialog
from test_ledger import get, put
from test_ui import go, shown, window  # noqa: F401

from pfm.i18n import tr
from pfm.ui.movement_dialogs import MovementDialog, OwnerDialog
from pfm.ui.payments_page import RecurringDialog, rhythm
from pfm.ui.rates_dialog import RatesDialog


def cells(table, row):
    return [table.item(row, c).text() for c in range(table.columnCount())]


def test_add_edit_and_void(window, app, account_id, shown):  # noqa: F811
    page = go(window, "movements")
    dialog = MovementDialog(page, app)
    dialog.concept.setText("Mercado")
    dialog.amount.setText("12,50")
    dialog.day.setDate(QDate(2026, 5, 4))
    dialog.spread.setChecked(True)
    dialog.start.setDate(QDate(2026, 5, 1))
    dialog.end.setDate(QDate(2026, 6, 30))
    dialog.save()
    page.refresh()
    assert cells(page.table, 0)[:4] == ["04/05/2026", "Mercado", "-12,50", "EUR"]
    page.table.selectRow(0)
    item = page.chosen()[0]
    edit = MovementDialog(page, app, item)
    assert edit.spread.isChecked() and edit.amount.text() == "12,50"
    edit.type.setCurrentIndex(edit.type.findData("refund"))
    edit.save()
    assert get(app, item.id).amount == D("12.5")
    page.on_void()
    assert page.table.rowCount() == 0 and "Anular 1" in shown[-1]
    page.voided.setChecked(True)
    page.table.selectRow(0)
    page.on_void()
    assert get(app, item.id).voided_at is None


def test_edit_imported(window, app, account_id):  # noqa: F811
    luis = app.people.save_user("Luis")
    n = put(app, account_id, "BAR", "-5", date(2026, 1, 5))
    page = go(window, "movements")
    dialog = MovementDialog(page, app, page.items[0])
    assert not hasattr(dialog, "amount")
    dialog.owner.kind.setCurrentIndex(dialog.owner.kind.findData("shared"))
    dialog.save()
    assert {x.user_id: x.percent for x in page.app.movements.search()[0].shares} == {1: D(50), luis: D(50)}
    dialog = OwnerDialog(page, app, app.movements.search())
    dialog.owner.kind.setCurrentIndex(dialog.owner.kind.findData("individual"))
    dialog.owner.person.setCurrentIndex(1)
    dialog.save()
    assert get(app, n).user_id == luis


def test_links(window, app, account_id, shown):  # noqa: F811
    other = app.people.save_account(name="Otra", type="checking", currency="EUR", holder_ids=[1], bank="Dos")
    out = put(app, account_id, "X", "-50", date(2026, 1, 5))
    put(app, other, "Y", "50", date(2026, 1, 5))
    page = go(window, "links")
    page.on_detect()
    assert "Por confirmar: 1" in page.message.text() and "Otra" in cells(page.table, 0)[2]
    page.table.selectRow(0)
    page.confirm.click()
    assert page.table.rowCount() == 0 and get(app, out).type == "transfer"
    page.status.setCurrentIndex(page.status.findData("confirmed"))
    page.refresh()
    page.table.selectRow(0)
    page.reject.click()
    movements = go(window, "movements")
    movements.table.selectAll()
    movements.on_link()
    assert get(app, out).type == "transfer" and not shown


def test_recurring(window, app, account_id, monkeypatch, shown):  # noqa: F811
    first = date.today() - timedelta(days=125)
    for n in range(5):
        put(app, account_id, "GIMNASIO SOL", "-30", first + timedelta(days=30 * n))
    page = go(window, "payments")
    monkeypatch.setattr(QDialog, "exec", lambda d: d.save() or 1)
    page.recurring.on_find()
    assert "GIMNASIO SOL" in shown[0] and cells(page.recurring.table, 0)[:3] == ["Gimnasio Sol", "30,00 EUR", "cada mes"]
    page.recurring.table.selectRow(0)
    page.recurring.on_edit()
    page.recurring.on_toggle()
    assert cells(page.recurring.table, 0)[-1] == "Desactivada"
    dialog = RecurringDialog(page, app)
    dialog.concept.setText("Seguro")
    dialog.amount.setText("300")
    dialog.interval.setValue(5)
    dialog.save()
    assert any(r.frequency_interval == 5 for r in app.recurring.list()) and rhythm("month", 5) == "cada 5 meses"


def test_analysis(window, app, account_id):  # noqa: F811
    assert go(window, "analysis").notes.text() == tr("analysis.no_data")
    put(app, account_id, "ALQUILER", "-12000", date(2026, 1, 5), accrual_start=date(2026, 1, 1), accrual_end=date(2026, 12, 31))
    put(app, account_id, "NOMINA", "2000", date(2026, 1, 5))
    page = go(window, "home") and go(window, "analysis")
    assert cells(page.months, 0)[:4] == ["Enero", "2.000,00", "12.000,00", "-10.000,00"]
    page.basis.setCurrentIndex(1)
    page.show_data()
    assert cells(page.months, 0)[2:5] == ["1.000,00", "1.000,00", "50 %"] and cells(page.months, 12)[2] == "12.000,00"
    assert "Sin clasificar: 2" in page.notes.text()


def test_rates(window, app, shown):  # noqa: F811
    dialog = RatesDialog(window, app)
    dialog.rate.setText("nada")
    dialog.on_add()
    assert shown == [tr("error.amount_invalid")]
    dialog.rate.setText("0,92")
    dialog.on_add()
    assert app.rates.list()[0].rate == D("0.92")
    dialog.table.selectRow(0)
    dialog.on_delete()
    assert app.rates.list() == []
