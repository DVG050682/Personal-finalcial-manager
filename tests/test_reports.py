"""Los tres Excel, leídos de vuelta."""
from datetime import date, datetime
from decimal import Decimal as D

import pytest
from openpyxl import load_workbook
from test_analysis import two_years  # noqa: F401
from test_classification import category
from test_imports import fails
from test_ledger import put, rent

from pfm.services.reports import FILES, KEEP, OLD

TODAY = date(2026, 3, 20)


@pytest.fixture
def full(two_years, account_id):  # noqa: F811
    app = two_years
    app.people.save_user("Luis")
    savings = app.people.save_account(name="Ahorro", type="savings", currency="EUR", holder_ids=[1], bank="Uno")
    put(app, account_id, "TRASPASO", "-500", date(2026, 2, 1))
    put(app, savings, "TRASPASO", "500", date(2026, 2, 1))
    app.links.detect()
    put(app, account_id, "=1+1", "-1.10", date(2026, 3, 2))
    put(app, account_id, "超市 ñ \x07", "-2", date(2026, 3, 3))
    put(app, account_id, "ALQUILER", "-1200", date(2026, 1, 9), accrual_start=date(2026, 1, 1), accrual_end=date(2026, 12, 31))
    app.classification.classify_pending()
    app.budgets.save(category(app, "transport"), None, "monthly", D(150), today=date(2026, 1, 1))
    app.budgets.save(None, None, "annual", D(9000), today=date(2026, 1, 1))
    app.recurring.save(rent(concept="IBI", amount=D(400), first=date(2026, 6, 1)), today=TODAY)
    app.reports.update(TODAY)
    return app


def books(app):
    return {x: load_workbook(app.reports.folder / n) for x, n in FILES.items()}


def grid(sheet):
    return [[c.value for c in row] for row in sheet.iter_rows()]


def test_same_data_in_three_languages(full):
    es, en, zh = books(full).values()
    assert es.sheetnames == ["Dashboard", "Resumen mensual", "Resumen anual", "Gastos por categorías", "Gastos por establecimiento",
                             "Gastos", "Ingresos", "Movimientos internos", "Presupuestos", "Gastos recurrentes", "Calendario de pagos",
                             "Configuración", "Movimientos_2025", "Movimientos_2026"]
    assert en.sheetnames[-1] == "Transactions_2026" and zh.sheetnames[-1] == "交易_2026"
    numbers = 0
    for first, *others in zip(es, en, zh, strict=True):
        for other in others:
            assert first.dimensions == other.dimensions and len(first._charts) == len(other._charts)
            for a, b in zip(first.iter_rows(), other.iter_rows()):
                for x, y in zip(a, b):
                    if isinstance(x.value, (int, float, datetime)) or isinstance(y.value, (int, float, datetime)):
                        assert x.value == y.value, (first.title, x.coordinate)
                        numbers += 1
    assert numbers > 500 and len(es["Dashboard"]._charts) == 5  # sin el de establecimientos: aquí no hay ninguno


def test_figures_match_the_engine(full):
    book = books(full)["es"]
    annual = {r[0]: r for r in grid(book["Resumen anual"]) if isinstance(r[0], int)}
    assert annual[2026][1:4] == [3, 3000, pytest.approx(1593.10)] and annual[2025][3] == 1200
    assert annual[2026][8] == 500 and annual[2026][9] == pytest.approx(4.3103)  # frente a 300 en los mismos meses
    listed = sum(r[5] for r in grid(book["Gastos"]) if isinstance(r[0], datetime))
    categories = next(r for r in grid(book["Gastos por categorías"]) if r[0] == "Total")
    assert listed == pytest.approx(1200 + 1593.10) == next(v for v in reversed(categories) if v is not None)
    monthly = {(r[0], r[1]): r for r in grid(book["Resumen mensual"])}
    assert monthly[2026, "Enero"][3:5] == [1320, 220] and monthly[2026, "Diciembre"][4] == 100
    budget = next(r for r in grid(book["Presupuestos"]) if r[1] == "Marzo")
    assert budget[5:9] == [150, 120, 30, 0.8]
    assert len([r for r in grid(book["Movimientos internos"]) if isinstance(r[0], datetime)]) == 2


def test_months_without_data_are_blank(full):
    rows = {r[0]: r for r in reversed(grid(books(full)["es"]["Dashboard"]))}
    assert rows["Marzo"][1] == 1000 and rows["Abril"][1:3] == [None, None] and rows["Abril"][3] == 100


def test_bank_text_is_never_a_formula_nor_translated(full):
    for language, book in books(full).items():
        assert not [c for s in book for row in s.iter_rows() for c in row if c.data_type == "f"]
        concepts = [r[1] for r in grid(book[book.sheetnames[-1]])]
        assert "=1+1" in concepts and "超市 ñ " in concepts
    assert "Supermarket" in str(grid(books(full)["en"]["Expenses"])) and "超市" in str(grid(books(full)["zh"]["类别支出"]))


def test_no_private_identifiers(full, account_id):
    text = "".join(str(grid(s)) for s in books(full)["es"])
    assert "ES91" not in text and "iban" not in text.lower()


def test_previous_versions_are_kept(full, monkeypatch):
    before = (full.reports.folder / FILES["es"]).read_bytes()
    put(full, 1, "NUEVO", "-5", date(2026, 3, 9))
    result = full.reports.update(TODAY)
    assert (result.previous / FILES["es"]).read_bytes() == before
    assert "NUEVO" in str(grid(books(full)["es"]["Gastos"])) and "REPSOL" in str(grid(books(full)["es"]["Movimientos_2025"]))
    for n in range(KEEP + 2):
        (full.reports.folder / OLD / f"20200101-0000{n:02}").mkdir()
    mine = full.reports.folder / OLD / "Mis cosas"
    mine.mkdir()
    full.reports.update(TODAY)
    assert mine.exists() and len(list((full.reports.folder / OLD).iterdir())) == KEEP + 1


def test_open_file_changes_nothing(full, monkeypatch):
    path = full.reports.folder / FILES["en"]
    original, before = type(path).open, {n: (full.reports.folder / n).read_bytes() for n in FILES.values()}

    def locked(self, *a, **k):
        if self == path and "+" in str(a):
            raise PermissionError
        return original(self, *a, **k)
    monkeypatch.setattr(type(path), "open", locked)
    fails("error.report_open", full.reports.update, TODAY)
    assert before == {n: (full.reports.folder / n).read_bytes() for n in FILES.values()}
    assert not list(full.reports.folder.glob("~*"))


def test_empty_database(app):
    app.reports.update(TODAY)
    assert len(books(app)["zh"].sheetnames) == 12


def test_folder(app, tmp_path):
    app.reports.set_folder(tmp_path / "Mis informes")
    app.reports.update(TODAY)
    assert (tmp_path / "Mis informes" / "Finanzas_ES.xlsx").exists() and app.reports.files()["es"][1].sha256
    (tmp_path / "x").write_text("")
    fails("error.report_folder", app.reports.set_folder, tmp_path / "x" / "y")
