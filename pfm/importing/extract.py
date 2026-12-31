"""De las filas de un extracto, los movimientos. Todo lo dudoso se marca; nada se descarta sin decirlo."""
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal

from ..core.currencies import CURRENCIES
from .layout import Layout, layout_signature, signature
from .readers import Cell, RawFile
from .values import normalize, parse_amount, parse_currency, parse_date


@dataclass
class ParsedRow:
    number: int  # correlativo dentro del archivo
    locator: str  # hoja y fila de Excel
    raw: list[str]
    date: date | None = None
    booking_date: date | None = None
    concept: str = ""
    amount: Decimal | None = None
    currency: str | None = None
    balance: Decimal | None = None
    reference: str | None = None
    problems: list[str] = field(default_factory=list)


@dataclass
class Extraction:
    rows: list[ParsedRow]
    ignored: list[str]  # filas de texto, sin fecha ni importe
    other_sheets: list[str]  # hojas con contenido que no se han leído
    balance_breaks: list[int] | None = None  # filas donde no cuadra el saldo; None si no hay saldos
    opening_balance: Decimal | None = None
    closing_balance: Decimal | None = None

    @property
    def period(self) -> tuple[date, date] | None:
        dates = [r.date for r in self.rows if r.date]
        return (min(dates), max(dates)) if dates else None


def extract(raw: RawFile, sheet_index: int, layout: Layout, currency: str) -> Extraction:
    """`currency`: la de la cuenta, para los extractos que no la indican."""
    main = raw.sheets[sheet_index]
    header = layout_signature(main, layout)
    result = Extraction([], [], [])
    for index, sheet in enumerate(raw.sheets):
        start = layout.header_row + 1 if index == sheet_index else None
        if start is None and layout.header_row >= 0:  # otras hojas con la misma tabla: un mes en cada una, por ejemplo
            start = next((i + 1 for i, row in enumerate(sheet.rows) if signature(row) == header), None)
        if start is None:
            if any(c is not None for row in sheet.rows for c in row):
                result.other_sheets.append(sheet.name)
            continue
        for number, cells in enumerate(sheet.rows[start:], start + 1):
            if all(c is None for c in cells) or (layout.header_row >= 0 and signature(cells) == header):
                continue
            texts = ["" if c is None else str(c) for c in cells]
            row = _row(cells, layout, currency)
            if row is None:
                result.ignored.append(" ".join(t for t in texts if t))
                continue
            row.number = len(result.rows) + 1
            row.locator = f"{sheet.name}!{number}"[-80:] if sheet.name else str(number)
            row.raw = texts
            result.rows.append(row)
    _check_balances(result)
    return result


def _row(cells: list[Cell], layout: Layout, currency: str) -> ParsedRow | None:
    def cell(name: str) -> Cell:
        index = layout.columns.get(name)
        return cells[index] if index is not None and index < len(cells) else None

    row = ParsedRow(0, "", [])
    given = [cell(n) for n in ("amount", "debit", "credit")]
    if cell("date") is None and all(c is None for c in given):
        return None
    row.date = parse_date(cell("date"), layout.date_order)
    if row.date is None and all(c is None for c in given):
        return None  # un aviso legal en la primera columna
    if row.date is None:
        row.problems.append("date")
    if cell("booking_date") is not None:
        row.booking_date = parse_date(cell("booking_date"), layout.date_order)
        if row.booking_date is None:
            row.problems.append("booking_date")

    row.concept = " · ".join(dict.fromkeys(str(c) for c in (cell("concept"), cell("detail")) if c is not None))[:500]
    if not row.concept:
        row.problems.append("concept")

    row.currency = currency
    if cell("currency") is not None:
        row.currency = parse_currency(cell("currency"))
        if row.currency != currency:
            row.problems.append("currency")

    row.amount = _amount(cell, layout)
    decimals = CURRENCIES.get(row.currency or currency, 2)
    if row.amount is None or row.amount != round(row.amount, decimals):
        row.amount = None
        row.problems.append("amount")
    if cell("balance") is not None:
        row.balance = parse_amount(cell("balance"), layout.decimal)
        if row.balance is None:
            row.problems.append("balance")
    if cell("reference") is not None:
        row.reference = str(cell("reference"))[:120]
    return row


def _amount(cell, layout: Layout) -> Decimal | None:
    if "amount" in layout.columns:
        value = parse_amount(cell("amount"), layout.decimal)
    else:
        parts = []
        for name in ("debit", "credit"):
            if cell(name) is None:
                parts.append(Decimal(0))
                continue
            part = parse_amount(cell(name), layout.decimal)
            if part is None:
                return None
            parts.append(part)
        debit, credit = parts
        if debit and credit or (cell("debit") is None and cell("credit") is None):
            return None
        # Unos bancos dan los cargos en negativo y otros en positivo; en ambos casos sale dinero.
        value = credit - abs(debit)
    return -value + 0 if value is not None and layout.invert else value


def _check_balances(result: Extraction) -> None:
    """Saldo anterior + importe = saldo. Un salto delata una fila perdida o mal leída."""
    rows = result.rows
    if sum(r.balance is not None for r in rows) < 2:
        return
    down, up = [], []  # del más antiguo al más reciente, o al revés
    for a, b in zip(rows, rows[1:]):
        if a.balance is None or b.balance is None or a.amount is None or b.amount is None:
            down.append(b.number), up.append(a.number)
            continue
        if a.balance + b.amount != b.balance:
            down.append(b.number)
        if b.balance + a.amount != a.balance:
            up.append(a.number)
    oldest_first = (rows[0].date or date.min) <= (rows[-1].date or date.max)
    ascending = len(down) < len(up) or (len(down) == len(up) and oldest_first)
    result.balance_breaks = down if ascending else up
    first, last = (rows[0], rows[-1]) if ascending else (rows[-1], rows[0])
    if first.balance is not None and first.amount is not None:
        result.opening_balance = first.balance - first.amount
    result.closing_balance = last.balance


def suggest_invert(result: Extraction, is_credit_card: bool) -> bool:
    """Solo una sugerencia para la pantalla de revisión del formato: en una tarjeta, casi todo son compras."""
    amounts = [r.amount for r in result.rows if r.amount]
    return is_credit_card and sum(a > 0 for a in amounts) > len(amounts) / 2


def normalized_concept(concept: str) -> str:
    return normalize(concept)[:500]
