"""Escribe un informe en un archivo de Excel, con gráficos."""
import re
from copy import copy
from datetime import date
from pathlib import Path

from openpyxl import Workbook
from openpyxl.chart import BarChart, LineChart, Reference
from openpyxl.chart.shapes import GraphicalProperties
from openpyxl.drawing.line import LineProperties
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.worksheet import Worksheet

from .content import Dashboard, Kind, Report, Sheet, Table

FORMATS = {Kind.MONEY: "#,##0.00", Kind.PERCENT: "0.0%", Kind.DATE: "dd/mm/yyyy", Kind.NUMBER: "General",
           Kind.TEXT: "@", Kind.WIDE: "@"}
WIDTHS = {Kind.MONEY: 15, Kind.PERCENT: 12, Kind.DATE: 12, Kind.NUMBER: 11, Kind.TEXT: 21, Kind.WIDE: 44}
INCOME, EXPENSE, BALANCE, BEFORE = "257DE0", "F47230", "00B894", "9CA3AF"
_FONT = "Arial"
_TITLE, _SUBTITLE = Font(name=_FONT, size=16, bold=True), Font(name=_FONT, size=11, bold=True)
_BODY, _NOTE, _BOLD = Font(name=_FONT, size=10), Font(name=_FONT, size=9, color="52606D"), Font(name=_FONT, size=10, bold=True)
_HEAD, _FILL = Font(name=_FONT, size=10, bold=True, color="FFFFFF"), PatternFill("solid", fgColor="17324D")
_TOP = Border(top=Side(style="thin", color="17324D"))
_ILLEGAL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")


def write(report: Report, path: Path) -> None:
    book = Workbook()
    book.remove(book.active)
    book.pfm_styles = {}
    zh = report.language == "zh"
    _dashboard(book.create_sheet(report.dashboard.name), report.dashboard, zh)
    for sheet in report.sheets:
        _sheet(book.create_sheet(sheet.name[:31]), sheet, zh)
    book.save(path)


def _put(ws: Worksheet, row: int, column: int, value, font: Font = _BODY, kind: Kind = Kind.TEXT, zh: bool = False):
    if isinstance(value, str):
        value = _ILLEGAL.sub("", value)
    cell = ws.cell(row, column, value)
    text = isinstance(value, str)
    if text:
        cell.data_type = "s"  # un concepto que empiece por «=» es texto, nunca una fórmula
    number_format = "General" if text or value is None else "yyyy-mm-dd" if isinstance(value, date) and zh else FORMATS[kind]
    # Dar formato celda a celda es lo que más tarda: se calcula una vez por libro y se reutiliza.
    styles = ws.parent.pfm_styles
    if (key := (id(font), number_format)) not in styles:
        cell.font, cell.number_format = font, number_format
        styles[key] = cell._style
    cell._style = copy(styles[key])
    return cell


def _table(ws: Worksheet, table: Table, row: int, zh: bool) -> int:
    """Devuelve la fila de los títulos."""
    if table.title:
        _put(ws, row, 1, table.title, _SUBTITLE)
        row += 1
    for column, (title, kind) in enumerate(table.columns, 1):
        cell = _put(ws, row, column, title, _HEAD)
        cell.fill = _FILL
        right = kind in (Kind.MONEY, Kind.PERCENT, Kind.NUMBER)
        cell.alignment = Alignment(horizontal="right" if right else "left", vertical="center", wrap_text=True)
        letter = get_column_letter(column)
        ws.column_dimensions[letter].width = max(ws.column_dimensions[letter].width if letter in ws.column_dimensions else 0, WIDTHS[kind])
    for number, values in enumerate(table.rows, 1):
        last = table.total and number == len(table.rows)
        for column, (value, (_, kind)) in enumerate(zip(values, table.columns), 1):
            if value is None and not last:
                continue
            cell = _put(ws, row + number, column, value, _BOLD if last else _BODY, kind, zh)
            if last:
                cell.border = _TOP
    return row


def _setup(ws: Worksheet, title: str, notes: list[str]) -> int:
    ws.sheet_view.showGridLines = False
    ws.page_setup.orientation, ws.page_setup.fitToHeight = "landscape", 0
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    _put(ws, 1, 1, title, _TITLE)
    for number, note in enumerate(notes, 2):
        _put(ws, number, 1, note, _NOTE)
    return len(notes) + 3


def _sheet(ws: Worksheet, sheet: Sheet, zh: bool) -> None:
    row = _setup(ws, sheet.title, sheet.notes)
    for number, table in enumerate(sheet.tables):
        head = _table(ws, table, row, zh)
        if len(sheet.tables) == 1:
            ws.freeze_panes = ws.cell(head + 1, 1)
            if table.rows:
                last = head + len(table.rows) - table.total
                ws.auto_filter.ref = f"A{head}:{get_column_letter(len(table.columns))}{last}"
                ws.print_title_rows = f"{head}:{head}"
        row = head + len(table.rows) + 3


# --- dashboard ---------------------------------------------------------------------------
def _dashboard(ws: Worksheet, d: Dashboard, zh: bool) -> None:
    row = _setup(ws, d.title, d.notes)
    for title, kind, value in d.indicators:
        _put(ws, row, 1, title)
        cell = _put(ws, row, 2, value, _BOLD, kind, zh)
        cell.alignment = Alignment(horizontal="right")
        row += 1
    row += 1
    heads = {}
    for name in ("months", "categories", "merchants", "years", "budgets"):
        if table := getattr(d, name):
            heads[name] = _table(ws, table, row, zh)
            row = heads[name] + len(table.rows) + 3
    ws.column_dimensions["A"].width = 36
    months, balance = heads["months"], d.months.columns[4][0]
    charts = [_columns(ws, d.months, months, (2, 3), (INCOME, EXPENSE), d.months.title),
              _line(ws, d.months, months, (5,), (BALANCE,), balance)]
    for name in ("categories", "merchants"):
        if getattr(d, name).rows:
            charts.append(_bars(ws, getattr(d, name), heads[name]))
    if d.years:
        charts.append(_line(ws, d.years, heads["years"], (2, 3), (BEFORE, EXPENSE), d.years.title))
    if d.budgets:
        charts.append(_columns(ws, d.budgets, heads["budgets"], (2, 3), (BEFORE, EXPENSE), d.budgets.title))
    for number, chart in enumerate(charts):
        ws.add_chart(chart, f"{'GP'[number % 2]}{4 + number // 2 * 17}")


def _finish(chart, ws: Worksheet, table: Table, head: int, columns, colors, title: str) -> None:
    for column, color in zip(columns, colors):
        chart.add_data(Reference(ws, min_col=column, min_row=head, max_row=head + len(table.rows)), titles_from_data=True)
        series = chart.series[-1]
        series.graphicalProperties = GraphicalProperties(solidFill=color)
        series.graphicalProperties.line.solidFill = color
    chart.set_categories(Reference(ws, min_col=1, min_row=head + 1, max_row=head + len(table.rows)))
    chart.title, chart.width, chart.height = title, 16, 8
    chart.title.overlay, chart.roundedCorners = False, False
    chart.x_axis.delete = chart.y_axis.delete = False
    chart.y_axis.number_format, chart.y_axis.majorGridlines.spPr = "#,##0", GraphicalProperties(ln=LineProperties(solidFill="E1E5EA", w=9525))
    if len(columns) > 1:
        chart.legend.position, chart.legend.overlay = "b", False
    else:
        chart.legend = None




def _columns(ws, table, head, columns, colors, title) -> BarChart:
    chart = BarChart()
    chart.type, chart.gapWidth, chart.overlap = "col", 60, -5
    _finish(chart, ws, table, head, columns, colors, title)
    chart.x_axis.tickLblPos = "low"
    return chart


def _bars(ws, table, head) -> BarChart:
    """Horizontales, con la mayor arriba. Un solo color: lo que distingue es la longitud."""
    chart = BarChart()
    chart.type, chart.gapWidth = "bar", 40
    _finish(chart, ws, table, head, (2,), (EXPENSE,), table.title)
    chart.x_axis.scaling.orientation = "maxMin"
    return chart


def _line(ws, table, head, columns, colors, title) -> LineChart:
    chart = LineChart()
    _finish(chart, ws, table, head, columns, colors, title)
    for series in chart.series:
        series.graphicalProperties.line.width = 28575
        series.smooth = False
    chart.x_axis.tickLblPos = "low"
    return chart
