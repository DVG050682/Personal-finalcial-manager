"""Interpretación de fechas, importes y textos. Lo que no se entiende con seguridad devuelve None: nunca se adivina."""
import re
import unicodedata
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation

from ..core.currencies import CURRENCIES
from .readers import Cell

DATE_ORDERS = ("dmy", "mdy", "ymd")
DECIMALS = (",", ".")
_MONTHS = {name: number for number, names in enumerate((
    "ENE JAN", "FEB", "MAR", "ABR APR", "MAY", "JUN", "JUL", "AGO AUG", "SEP SEPT SET", "OCT", "NOV", "DIC DEC"), 1)
    for name in names.split()}
_SYMBOLS = {"€": "EUR", "$": "USD", "£": "GBP", "RMB": "CNY", "人民币": "CNY", "EURO": "EUR", "EUROS": "EUR"}


def normalize(text: str) -> str:
    """Mayúsculas, sin acentos y con espacios simples. Conserva números y signos: distinguen movimientos."""
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c))
    return " ".join(text.upper().split())


def parse_date(cell: Cell, order: str) -> date | None:
    if isinstance(cell, date):
        return cell
    if isinstance(cell, Decimal):  # número de serie de Excel, si la celda no tenía formato de fecha
        return date(1899, 12, 30) + timedelta(days=int(cell)) if 20000 < cell < 80000 else None
    if not cell:
        return None
    text = re.sub(r"[ T]\d{1,2}:\d{2}(:\d{2}([.,]\d+)?)?( ?[AP]M|Z)?$", "", normalize(cell)).strip()
    if m := re.fullmatch(r"(\d{4})(?:[-/. ]|年)(\d{1,2})(?:[-/. ]|月)(\d{1,2})日?", text):
        return _date(*m.groups())
    if m := re.fullmatch(r"(\d{4})(\d{2})(\d{2})", text):
        return _date(*m.groups())
    if m := re.fullmatch(r"(\d{1,2})(?: DE |[-/. ])([A-Z]{3,10})\.?(?: DE |[-/. ])(\d{4}|\d{2})", text):
        month = _MONTHS.get(m[2]) or _MONTHS.get(m[2][:3])
        return _date(m[3], month, m[1]) if month else None
    if m := re.fullmatch(r"(\d{1,2})[-/. ](\d{1,2})[-/. ](\d{4}|\d{2})", text):
        a, b, c = m.groups()
        if order == "dmy":
            return _date(c, b, a)
        if order == "mdy":
            return _date(c, a, b)
        return _date(a, b, c) if len(c) == 2 else None
    return None


def _date(year, month, day) -> date | None:
    year = int(year)
    try:
        return date(year + 2000 if year < 100 else year, int(month), int(day))
    except ValueError:
        return None


def parse_amount(cell: Cell, decimal: str) -> Decimal | None:
    if isinstance(cell, Decimal):
        # Una suma en Excel puede dar 1234.5600000000002: eso es ruido de coma flotante, no céntimos.
        rounded = cell.quantize(Decimal("0.0001"))
        return rounded.normalize() + 0 if abs(cell - rounded) < Decimal("0.000001") else None
    if not isinstance(cell, str):
        return None
    text = normalize(cell).replace("−", "-").replace("–", "-")
    text = re.sub(r"^(?:[€$£¥]|[A-Z]{3})|(?:[€$£¥]|EUROS?|[A-Z]{3})$", "", text.replace(" ", ""))
    negative = False
    if m := re.fullmatch(r"\((.+)\)", text):
        text, negative = m[1], True
    elif text.endswith("-"):
        text, negative = text[:-1], True
    elif text[:1] in "+-":
        text, negative = text[1:], text[:1] == "-"
    text = re.sub(r"^[€$£¥]", "", text)
    group = "." if decimal == "," else ","
    if not re.fullmatch(rf"(\d+|\d{{1,3}}(?:{re.escape(group)}\d{{3}})+|\d{{1,3}}(?:'\d{{3}})+)"
                        rf"(?:{re.escape(decimal)}\d{{1,4}})?", text):
        return None
    try:
        value = Decimal(text.replace(group, "").replace("'", "").replace(decimal, "."))
    except InvalidOperation:
        return None
    return -value if negative else value


def parse_currency(cell: Cell) -> str | None:
    if not isinstance(cell, str):
        return None
    code = normalize(cell)
    code = _SYMBOLS.get(code, code)
    return code if code in CURRENCIES else None


def possible_date_orders(cells: list[Cell]) -> list[str]:
    """Órdenes con los que se entienden todas las fechas de texto. Más de uno: ambiguo."""
    texts = [c for c in cells if isinstance(c, str) and re.search(r"\d", c)]
    results = {}
    for order in DATE_ORDERS:
        dates = tuple(parse_date(t, order) for t in texts)
        if None not in dates and dates not in results.values():
            results[order] = dates
    return list(results)


def possible_decimals(cells: list[Cell]) -> list[str]:
    texts = [c for c in cells if isinstance(c, str) and re.search(r"\d", c)]
    results = {}
    for decimal in DECIMALS:
        values = tuple(parse_amount(t, decimal) for t in texts)
        if None not in values and values not in results.values():
            results[decimal] = values
    return list(results)
