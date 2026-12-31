"""Lectura e interpretación de extractos y detección de duplicados. Todos los datos son inventados."""
import zipfile
from datetime import date
from decimal import Decimal as D

import openpyxl
import pytest
import xlwt

from pfm.core.enums import DuplicateStatus as S
from pfm.core.errors import AppError
from pfm.importing.duplicates import Entry, Statement, find_duplicates, fingerprint
from pfm.importing.extract import extract, suggest_invert
from pfm.importing.layout import Layout, guess, guess_formats, identifiers
from pfm.importing.readers import read_file
from pfm.importing.values import normalize, parse_amount, parse_date, possible_date_orders, possible_decimals

IBAN = "ES91 2100 0418 4502 0005 1332"
HEADER = ["Fecha", "Fecha valor", "Concepto", "Importe", "Saldo"]
ROWS = [[date(2026, 1, 5), date(2026, 1, 6), "Café Sol", -1.1, 98.9],
        [date(2026, 1, 7), date(2026, 1, 7), "Nómina", 1500.0, 1598.9],
        [date(2026, 1, 9), date(2026, 1, 9), "Súper", -98.95, 1499.95]]


def xlsx(path, rows, *others):
    book = openpyxl.Workbook()
    for row in rows:
        book.active.append(row)
    for n, sheet in enumerate(others):
        extra = book.create_sheet(f"Otra{n}")
        for row in sheet:
            extra.append(row)
    book.save(path)
    return path


def read(path, currency="EUR"):
    raw = read_file(path)
    sheet, layout = guess(raw)
    return raw, layout, extract(raw, sheet, layout, currency)


def summary(result):
    return [(r.date, r.concept, r.amount, r.balance) for r in result.rows]


EXPECTED = [(date(2026, 1, 5), "Café Sol", D("-1.1"), D("98.9")), (date(2026, 1, 7), "Nómina", D(1500), D("1598.9")),
            (date(2026, 1, 9), "Súper", D("-98.95"), D("1499.95"))]


# --- formatos ------------------------------------------------------------------------------
def test_xlsx(tmp_path):
    raw, layout, result = read(xlsx(tmp_path / "a.xlsx", [["Titular", "X"], ["Cuenta", IBAN], [], HEADER, *ROWS]))
    assert raw.format == "xlsx" and layout.header_row == 3 and layout.complete
    assert summary(result) == EXPECTED and result.balance_breaks == []
    assert (result.opening_balance, result.closing_balance) == (D(100), D("1499.95"))
    assert result.rows[0].booking_date == date(2026, 1, 6) and result.rows[0].locator == "Sheet!5"
    assert identifiers(raw.sheets[0], 3)[0] == {IBAN.replace(" ", "")}


def test_real_xls(tmp_path):
    book = xlwt.Workbook()
    sheet, style = book.add_sheet("Mov"), xlwt.easyxf(num_format_str="DD/MM/YYYY")
    for r, row in enumerate([HEADER, *ROWS]):
        for c, value in enumerate(row):
            sheet.write(r, c, value, *([style] if isinstance(value, date) else []))
    book.save(str(tmp_path / "a.xls"))
    raw, _, result = read(tmp_path / "a.xls")
    assert raw.format == "xls" and summary(result) == EXPECTED


def test_html_disguised_as_xls(tmp_path):
    cells = "".join("<tr>" + "".join(f"<td>{c}</td>" for c in row) + "</tr>" for row in [
        HEADER, ["05/01/2026", "06/01/2026", "Caf&eacute; Sol", "-1,10&nbsp;€", "98,90 €"],
        ["07/01/2026", "07/01/2026", "Nómina", "1.500,00 €", "1.598,90 €"],
        ["09/01/2026", "09/01/2026", "Súper", "-98,95 €", "1.499,95 €"]])
    (tmp_path / "a.xls").write_text(f"<html><table>{cells}</table></html>", "cp1252")
    assert summary(read(tmp_path / "a.xls")[2]) == EXPECTED


def test_ods(tmp_path):
    def cell(v):
        if isinstance(v, date):
            return f'<table:table-cell office:value-type="date" office:date-value="{v}"/>'
        if isinstance(v, float):
            return f'<table:table-cell office:value-type="float" office:value="{v}"/>'
        return f'<table:table-cell office:value-type="string"><text:p>{v}</text:p></table:table-cell>'
    rows = "".join(f"<table:table-row>{''.join(map(cell, r))}</table:table-row>" for r in [HEADER, *ROWS])
    ns = " ".join(f'xmlns:{n}="urn:oasis:names:tc:opendocument:xmlns:{n}:1.0"' for n in ("office", "table", "text"))
    with zipfile.ZipFile(tmp_path / "a.ods", "w") as z:
        z.writestr("mimetype", "application/vnd.oasis.opendocument.spreadsheet")
        z.writestr("META-INF/manifest.xml", '<?xml version="1.0"?><manifest:manifest xmlns:manifest="urn:oasis:names:tc:'
                   'opendocument:xmlns:manifest:1.0"/>')
        z.writestr("content.xml", f'<?xml version="1.0"?><office:document-content {ns}><office:body><office:spreadsheet>'
                   f'<table:table table:name="H">{rows}</table:table></office:spreadsheet></office:body>'
                   '</office:document-content>')
    raw, _, result = read(tmp_path / "a.ods")
    assert raw.format == "ods" and summary(result) == EXPECTED


@pytest.mark.parametrize("encoding", ["utf-8", "utf-8-sig", "cp1252", "utf-16"])
@pytest.mark.parametrize("sep", [";", "\t", "|"])
def test_csv(tmp_path, encoding, sep):
    lines = [["Movimientos de la cuenta"], [], HEADER, ["05/01/2026", "06/01/2026", "Café Sol", "-1,10", "98,90"],
             ["07/01/2026", "07/01/2026", "Nómina", "1.500,00", "1.598,90"],
             ["09/01/2026", "09/01/2026", "Súper", "-98,95", "1.499,95"]]
    (tmp_path / "a.csv").write_bytes("\r\n".join(sep.join(r) for r in lines).encode(encoding))
    assert summary(read(tmp_path / "a.csv")[2]) == EXPECTED


def test_chinese_csv(tmp_path):
    text = "交易日期,摘要,支出,收入,余额\n2026-01-13,超市购物,12.50,,87.50\n2026-01-14,工资收入,,100.00,187.50\n"
    (tmp_path / "a.csv").write_bytes(text.encode("gb18030"))
    result = read(tmp_path / "a.csv", "CNY")[2]
    assert [(r.concept, r.amount) for r in result.rows] == [("超市购物", D("-12.50")), ("工资收入", D("100.00"))]
    assert result.balance_breaks == []


@pytest.mark.parametrize("data, key", [
    (b"", "error.file_empty"), (b"%PDF-1.7 ...", "error.file_pdf"), (b"PK\x03\x04roto", "error.file_unreadable"),
    (b"\xd0\xcf\x11\xe0" + b"x" * 600, "error.file_unreadable"), (b"hola\nadios", "error.file_unreadable")])
def test_unreadable_files(tmp_path, data, key):
    (tmp_path / "a.xlsx").write_bytes(data)
    with pytest.raises(AppError) as e:
        read_file(tmp_path / "a.xlsx")
    assert e.value.key == key


# --- valores -------------------------------------------------------------------------------
@pytest.mark.parametrize("text, decimal, expected", [
    ("1.234,56", ",", "1234.56"), ("1,234.56", ".", "1234.56"), ("-12,3 €", ",", "-12.3"), ("12,30-", ",", "-12.30"),
    ("(5.00)", ".", "-5.00"), ("+7", ",", "7"), ("−3,00", ",", "-3.00"), ("EUR 4,50", ",", "4.50"),
    ("1'234.50", ".", "1234.50"), ("-€5.10", ".", "-5.10"), ("1.234.567,00", ",", "1234567.00"),
    ("1.234,56", ".", None), ("12.34", ",", None), ("1.23,4", ",", None), ("abc", ",", None), ("", ",", None),
    ("12,34 56,78", ",", None), ("--5", ",", None)])
def test_amounts(text, decimal, expected):
    assert parse_amount(text, decimal) == (None if expected is None else D(expected))


def test_numeric_amounts():
    assert parse_amount(D("1234.5600000000002"), ",") == D("1234.56")
    assert parse_amount(D("0.123456"), ",") is None


@pytest.mark.parametrize("cell, order, expected", [
    ("05/01/2026", "dmy", (2026, 1, 5)), ("05/01/2026", "mdy", (2026, 5, 1)), ("2026-01-05", "dmy", (2026, 1, 5)),
    ("5-1-26", "dmy", (2026, 1, 5)), ("20260105", "dmy", (2026, 1, 5)), ("05 ene. 2026", "dmy", (2026, 1, 5)),
    ("5 de enero de 2026", "dmy", (2026, 1, 5)), ("05/01/2026 13:45:10", "dmy", (2026, 1, 5)),
    ("2026年1月5日", "dmy", (2026, 1, 5)), (D(46027), "dmy", (2026, 1, 5)), ("31/02/2026", "dmy", None),
    ("13/13/2026", "dmy", None), ("Total", "dmy", None), (D(12), "dmy", None)])
def test_dates(cell, order, expected):
    assert parse_date(cell, order) == (date(*expected) if expected else None)


def test_ambiguity_is_detected():
    assert possible_date_orders(["05/01/2026", "06/01/2026"]) == ["dmy", "mdy"]
    assert possible_date_orders(["05/01/2026", "25/01/2026"]) == ["dmy"]
    assert possible_date_orders(["05/05/2026"]) == ["dmy"]  # da igual el orden
    assert possible_decimals(["1.234"]) == [",", "."] and possible_decimals(["1.234", "0,50"]) == [","]
    assert possible_decimals(["15"]) == [","]


# --- extracción ----------------------------------------------------------------------------
def test_doubtful_rows_are_marked_and_text_is_reported(tmp_path):
    rows = [HEADER, *ROWS, ["32/01/2026", None, "Mal", -1, None], [date(2026, 1, 10), None, "Sin importe", None, None],
            [date(2026, 1, 11), None, None, -3, None], [None, None, "TOTAL", 1400.0, None],
            [date(2026, 1, 12), None, "Decimales", -1.234, None], ["Documento informativo"]]
    result = read(xlsx(tmp_path / "a.xlsx", rows))[2]
    assert [r.problems for r in result.rows] == [[], [], [], ["date"], ["amount"], ["concept"], ["date"], ["amount"]]
    assert result.ignored == ["Documento informativo"]


def test_missing_row_breaks_the_balance(tmp_path):
    for order in (1, -1):  # del más antiguo al más reciente, y al revés
        rows = [ROWS[0], ROWS[1], ROWS[2], [date(2026, 1, 12), None, "Gas", -9.95, 1490.0]][::order]
        path = xlsx(tmp_path / "a.xlsx", [HEADER, *rows])
        assert read(path)[2].balance_breaks == []
        del rows[1]
        assert len(read(xlsx(path, [HEADER, *rows]))[2].balance_breaks) == 1


def test_debit_and_credit_columns(tmp_path):
    rows = [["Fecha", "Descripción", "Cargo", "Abono"], [date(2026, 1, 5), "A", 5, None],
            [date(2026, 1, 5), "B", -6, None], [date(2026, 1, 5), "C", None, 7], [date(2026, 1, 5), "D", 1, 2],
            [date(2026, 1, 5), "E", None, None]]
    result = read(xlsx(tmp_path / "a.xlsx", rows))[2]
    assert [r.amount for r in result.rows] == [-5, -6, 7, None, None]


def test_card_statement_with_positive_purchases(tmp_path):
    path = xlsx(tmp_path / "a.xlsx", [["Fecha", "Comercio", "Importe"], [date(2026, 1, 5), "A", 5],
                                     [date(2026, 1, 6), "B", 6], [date(2026, 1, 7), "Devolución", -2]])
    raw, layout, result = read(path)
    assert suggest_invert(result, True) and not suggest_invert(result, False)
    inverted = extract(raw, 0, Layout(layout.header_row, layout.columns, invert=True), "EUR")
    assert [r.amount for r in inverted.rows] == [-5, -6, 2]


def test_sheets(tmp_path):
    result = read(xlsx(tmp_path / "a.xlsx", [HEADER, ROWS[0]], [["Aviso"], HEADER, ROWS[1]], [["Resumen"]]))[2]
    assert [r.concept for r in result.rows] == ["Café Sol", "Nómina"] and result.other_sheets == ["Otra1"]


def test_unknown_columns_are_not_guessed(tmp_path):
    raw, layout, _ = read(xlsx(tmp_path / "a.xlsx", [["Cuándo", "Qué", "Cuánto"], [date(2026, 1, 5), "A", 5]]))
    assert not layout.complete and layout.header_row == 0


def test_ambiguous_formats_are_reported(tmp_path):
    (tmp_path / "a.csv").write_text("Fecha;Concepto;Importe\n05/01/2026;A;1.234\n06/01/2026;B;2.500\n", "utf-8")
    raw = read_file(tmp_path / "a.csv")
    assert guess_formats(raw.sheets[0], guess(raw)[1])[1] == ["date_order", "decimal"]


def test_other_currency_is_marked(tmp_path):
    rows = [["Fecha", "Concepto", "Importe", "Divisa"], [date(2026, 1, 5), "A", -5, "EUR"],
            [date(2026, 1, 5), "B", -5, "USD"]]
    assert [r.problems for r in read(xlsx(tmp_path / "a.xlsx", rows))[2].rows] == [[], ["currency"]]


def test_card_number_ending(tmp_path):
    raw = read_file(xlsx(tmp_path / "a.xlsx", [["Tarjeta **** **** **** 1234"], HEADER, *ROWS]))
    assert identifiers(raw.sheets[0], 1) == (set(), {"1234"})


def test_normalize():
    assert normalize("  Café   Ñandú 12 ") == "CAFE NANDU 12"


# --- duplicados ----------------------------------------------------------------------------
JAN, FEB = (date(2026, 1, 1), date(2026, 1, 31)), (date(2026, 1, 15), date(2026, 2, 28))


def entry(key, day, amount="-5", concept="CAFE", period=JAN, ledger="a1", **extra):
    amount = D(amount)
    return Entry(key, ledger, day, amount, concept, fingerprint(ledger, day, amount, concept), periods=[period], **extra)


def statuses(files, stored=()):
    found = find_duplicates(files, list(stored))
    return [found[e.key].status for f in files for e in f]


D20 = date(2026, 1, 20)


def test_overlap_counts_identical_purchases():
    old = [entry("t1", D20)]
    assert statuses([[entry("r1", D20, period=FEB), entry("r2", D20, period=FEB)]], old) == [S.CONFIRMED, S.NEW]
    assert statuses([[entry("r1", D20), entry("r2", D20)]]) == [S.NEW, S.NEW]


def test_overlap_between_files_of_the_same_import():
    files = [[entry("a", D20)], [entry("b", D20, period=FEB)], [entry("c", D20)]]
    assert statuses(files) == [S.NEW, S.CONFIRMED, S.CONFIRMED]


def test_edge_day_is_only_possible_unless_balance_matches():
    edge = date(2026, 1, 31)
    assert statuses([[entry("r", edge, period=FEB)]], [entry("t", edge)]) == [S.POSSIBLE]
    assert statuses([[entry("r", edge, period=FEB, balance=D(9))]], [entry("t", edge, balance=D(9))]) == [S.CONFIRMED]


def test_balance_pairs_the_right_one():
    old = [entry("t1", D20, balance=D(10)), entry("t2", D20, balance=D(5))]
    found = find_duplicates([[entry("r", D20, period=FEB, balance=D(5))]], old)
    assert found["r"].of == "t2"
    assert statuses([[entry("r", D20, period=FEB, balance=D(1))]], old) == [S.POSSIBLE]


def test_bank_reference():
    old = [entry("t", D20, reference="X1")]
    moved = entry("r", date(2026, 1, 22), concept="OTRO TEXTO", period=FEB, reference="X1")
    assert statuses([[moved]], old) == [S.CONFIRMED]
    useless = [entry(n, D20, concept=c, period=FEB, reference="X1") for n, c in (("r1", "ZZZ"), ("r2", "WWW"))]
    assert statuses([useless], old) == [S.NEW, S.NEW]


def test_changed_text_or_date():
    old = [entry("t", D20, concept="COMPRA TARJ. CAFE SOL")]
    assert statuses([[entry("r", D20, concept="CAFE SOL", period=FEB)]], old) == [S.UPDATE]
    assert statuses([[entry("r", date(2026, 1, 22), concept="CAFE SOL", period=FEB)]], old) == [S.POSSIBLE]
    assert statuses([[entry("r", date(2026, 1, 27), concept="CAFE SOL", period=FEB)]], old) == [S.NEW]
    assert statuses([[entry("r", D20, concept="FARMACIA", period=FEB)]], old) == [S.NEW]


def test_closest_day_is_paired_first():
    old = [entry(f"t{d}", date(2026, 1, d)) for d in (17, 18, 20)]
    found = find_duplicates([[entry("a", D20, concept="COMPRA CAFE", period=FEB)]], old)
    assert (found["a"].status, found["a"].of) == (S.UPDATE, "t20")


@pytest.mark.parametrize("opening, expected", [(D(50), S.NEW), (D(51), S.POSSIBLE), (None, S.POSSIBLE)])
def test_consecutive_statements_do_not_overlap(opening, expected):
    """Un café diario no es un duplicado del de ayer si un extracto empieza con el saldo en que acabó el otro."""
    last, first = date(2026, 1, 31), date(2026, 2, 1)
    january = Statement("a1", date(2026, 1, 1), last, D(100), D(50))
    february = Statement("a1", first, date(2026, 2, 28), opening, D(10))
    rows = [entry("r", first, period=(first, february.end))]
    assert find_duplicates([rows], [entry("t", last)], [february], [january])["r"].status == expected
    # Y al importar primero el más reciente.
    later = find_duplicates([[entry("t", last)]], [entry("r", first)], [january], [february])["t"].status
    assert later == expected


def test_other_ledger_or_amount_is_new_and_manual_is_possible():
    old = [entry("t", D20)]
    assert statuses([[entry("r", D20, ledger="c1")]], old) == [S.NEW]
    assert statuses([[entry("r", D20, amount="-5.01")]], old) == [S.NEW]
    assert statuses([[entry("r", D20, concept="BAR", period=FEB)]], [entry("t", D20, concept="X", manual=True)]) == [S.POSSIBLE]
