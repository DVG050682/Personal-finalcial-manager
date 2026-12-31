"""Importar, revisar y consultar desde la ventana."""
from datetime import date
from decimal import Decimal as D
from pathlib import Path

import pytest
from PySide6.QtWidgets import QApplication, QFileDialog
from test_importing import xlsx
from test_imports import bank  # noqa: F401
from test_ui import go, shown, window  # noqa: F401

from pfm.i18n import set_language
from pfm.ui import statement_dialog
from pfm.ui.common import format_amount, read_amount
from pfm.ui.review_model import COLUMNS
from pfm.ui.statement_dialog import StatementDialog


@pytest.fixture
def choose(monkeypatch):
    """Elige archivos y acepta el formato propuesto."""
    asked = []

    def accept(dialog):
        asked.append(dialog)
        assert dialog.save.isEnabled(), dialog.status.text()
        return 1

    def use(*paths):
        asked.clear()
        monkeypatch.setattr(QFileDialog, "getOpenFileNames", lambda *a, **k: ([str(p) for p in paths], ""))
        monkeypatch.setattr(StatementDialog, "exec", accept)
        return asked
    return use


def select(panel, *rows):
    panel.table.clearSelection()
    panel._select({panel.model.rows[r].id for r in rows})


def cell(panel, row, column):
    return panel.model.index(row, COLUMNS.index(column))


def test_import_review_and_confirm(bank, window, choose, shown):  # noqa: F811
    page = go(window, "import")
    asked = choose(bank.file([*bank.year[:4], ["32/01/2026", None, "Farmacia", -7, None]]))
    page.on_choose()
    panel = page.review
    assert len(asked) == 1 and page.stack.currentWidget() is panel
    assert panel.model.rowCount() == 5 and not panel.confirm.isEnabled()

    panel.model.setData(cell(panel, 4, "date"), "05/01/2026")
    panel.model.setData(cell(panel, 1, "amount"), "-1.234,5")
    QApplication.processEvents()
    assert panel.rows[1].amount == D("-1234.5") and panel.confirm.isEnabled()
    panel.model.setData(cell(panel, 1, "amount"), "nada")
    QApplication.processEvents()
    assert shown[-1] == "Importe no válido." and panel.rows[1].amount == D("-1234.5")

    select(panel, 1, 2)
    food = next(a for a in panel.menus["set_category"].actions() if a.text() == "Alimentación")
    next(a for a in food.menu().actions() if a.text() == "Cafeterías").trigger()
    assert [panel.model.text(panel.rows[n], "category") for n in (1, 2, 3)] == ["Cafeterías"] * 3  # la 3 tiene el mismo concepto
    assert len(panel.selected()) == 2  # la selección se conserva
    panel.status.setCurrentIndex(panel.status.findData("unclassified"))
    panel.show_rows()
    assert panel.model.rowCount() == 0  # las reglas de partida reconocen el resto
    panel.status.setCurrentIndex(0)
    panel.show_rows()

    select(panel, 0)
    panel.actions[1].click()  # no importar
    panel.confirm.click()
    assert shown[-1] == "Importación terminada: 4 movimientos nuevos."
    assert page.stack.currentIndex() == 0 and page.history.item(0, 5).text() == "4"

    movements = go(window, "movements")
    assert movements.table.rowCount() == 4
    movements.search.setText("farmácia")
    movements.show_rows()
    movements.table.selectRow(0)
    assert movements.table.item(0, 0).text() == "05/01/2026" and "extracto1.xlsx" in movements.sources.text()


def test_second_month_does_not_ask(bank, window, choose):  # noqa: F811
    bank.load(bank.months(1, 1))
    page = go(window, "import")
    asked = choose(bank.months(1, 2))
    page.on_choose()
    assert not asked and page.review.confirm.isEnabled()
    assert "Se importarán: 28" in page.review.summary.text()


def test_discard(bank, window, choose):  # noqa: F811
    page = go(window, "import")
    choose(bank.months(1, 1))
    page.on_choose()
    go(window, "home")
    assert go(window, "import").stack.currentIndex() == 1  # sigue pendiente
    page.review.on_cancel()
    assert page.stack.currentIndex() == 0 and bank.app.people.transaction_count() == 0


def test_errors_are_explained(bank, window, choose, shown):  # noqa: F811
    pdf = bank.folder / "a.pdf"
    pdf.write_bytes(b"%PDF-1.7")
    page = go(window, "import")
    choose(pdf)
    page.on_choose()
    assert "a.pdf: Es un PDF" in shown[-1]
    choose(pdf, bank.months(1, 1))
    page.on_choose()
    assert "Es un PDF" in page.review.warning.text() and page.review.model.rowCount() == 31


def test_unknown_columns_are_assigned_by_hand(bank, window):  # noqa: F811
    path = xlsx(bank.folder / "raro.xlsx", [["Cuándo", "Qué", "Cuánto"], [date(2026, 1, 5), "A", 5],
                                           [date(2026, 1, 6), "B", 6]])
    draft = bank.app.statements.prepare([Path(path)])[0][0]
    dialog = StatementDialog(window, bank.app, draft)
    assert not dialog.save.isEnabled()
    for name, column in (("date", 0), ("concept", 1), ("amount", 2)):
        dialog.columns[name].setCurrentIndex(column + 1)
        dialog.on_columns()
    assert not dialog.save.isEnabled()  # falta la cuenta
    dialog.owner.setCurrentIndex(2)  # la tarjeta de crédito: propone cambiar el signo
    assert dialog.save.isEnabled() and dialog.invert.isChecked()
    assert dialog.sample.item(0, 3).text() == "-5,00"
    bank.app.imports.confirm(bank.app.imports.start([draft]))
    again = xlsx(bank.folder / "raro2.xlsx", [["Cuándo", "Qué", "Cuánto"], [date(2026, 2, 5), "C", 7]])
    remembered = bank.app.statements.prepare([Path(again)])[0][0]
    assert (remembered.card_id, remembered.layout.invert) == (bank.card, True)
    dialog = StatementDialog(window, bank.app, remembered)
    assert dialog.save.isEnabled() and dialog.sample.item(0, 3).text() == "-7,00"


def test_file_without_titles(bank, window):  # noqa: F811
    path = bank.folder / "sin.csv"
    path.write_text("05/01/2026;Pan;-1,50\n25/01/2026;Luz;-40,00\n", "utf-8")
    draft = bank.app.statements.prepare([path])[0][0]
    dialog = StatementDialog(window, bank.app, draft)
    assert dialog.header.value() == 0
    dialog.owner.setCurrentIndex(1)
    for name, column in (("date", 0), ("concept", 1), ("amount", 2)):
        dialog.columns[name].setCurrentIndex(column + 1)
        dialog.on_columns()
    assert dialog.save.isEnabled() and dialog.sample.rowCount() == 2


def test_ambiguous_dates_are_flagged(bank, window):  # noqa: F811
    path = bank.folder / "amb.csv"
    path.write_text("Fecha;Concepto;Importe\n05/01/2026;Pan;-1,50\n06/01/2026;Luz;-40,00\n", "utf-8")
    dialog = StatementDialog(window, bank.app, bank.app.statements.prepare([path])[0][0])
    assert "dos maneras" in dialog.warning.text()
    dialog.date_order.setCurrentIndex(1)
    dialog.on_formats()
    assert dialog.sample.item(0, 1).text() == "01/05/2026"


def test_amount_text():
    assert [format_amount(D(v)) for v in ("-1234.5", "0", "1234567.8912", "100")] == [
        "-1.234,50", "0,00", "1.234.567,8912", "100,00"]
    try:
        set_language("en")
        assert format_amount(D("-1234.5")) == "-1,234.50" and read_amount("1,234.50") == D("1234.50")
    finally:
        set_language("es")


def test_owner_names(bank):  # noqa: F811
    assert statement_dialog.owners(bank.app) == [("Nómina", bank.account, None), ("Visa (Nómina)", bank.account, bank.card)]
