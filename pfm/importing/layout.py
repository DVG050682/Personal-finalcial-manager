"""Dónde está cada dato en un extracto: fila de cabecera, columnas y formatos."""
import hashlib
import re
from dataclasses import asdict, dataclass, field, replace

from ..core.iban import normalize_iban
from ..core.errors import AppError
from .readers import Cell, RawFile, Sheet
from .values import normalize, parse_date, possible_date_orders, possible_decimals

HEADER_ROWS = 60  # hasta dónde se busca la cabecera
FIELDS = ("date", "booking_date", "concept", "detail", "amount", "debit", "credit", "balance", "currency", "reference")
_NAMES = {
    "date": "FECHA|FECHA OPERACION|FECHA DE OPERACION|FECHA DE LA OPERACION|F. OPERACION|F OPERACION|FECHA OPER|"
            "F. OPER|FECHA MOVIMIENTO|FECHA DEL MOVIMIENTO|FECHA COMPRA|DATE|TRANSACTION DATE|OPERATION DATE|"
            "STARTED DATE|交易日期|日期|交易时间",
    "booking_date": "FECHA VALOR|FECHA DE VALOR|F. VALOR|F VALOR|VALOR|FECHA CONTABLE|FECHA CONTABILIZACION|"
                    "FECHA DE CONTABILIZACION|VALUE DATE|BOOKING DATE|POSTING DATE|POST DATE|COMPLETED DATE|记账日期|入账日期",
    "concept": "CONCEPTO|DESCRIPCION|DESCRIPCION DE LA OPERACION|MOVIMIENTO|DETALLE|COMERCIO|ESTABLECIMIENTO|"
               "OPERACION|DESCRIPTION|CONCEPT|PAYEE|MERCHANT|DETAILS|摘要|交易说明|交易摘要|商户名称",
    "detail": "MAS DATOS|OBSERVACIONES|DETALLES|INFORMACION ADICIONAL|CONCEPTO AMPLIADO|COMENTARIO|BENEFICIARIO|"
              "NOTES|MEMO|ADDITIONAL INFORMATION|备注|附言",
    "amount": "IMPORTE|IMPORTE OPERACION|IMPORTE DE LA OPERACION|CANTIDAD|AMOUNT|TRANSACTION AMOUNT|金额|交易金额",
    "debit": "CARGO|CARGOS|DEBE|ADEUDO|ADEUDOS|DEBITO|PAGOS|GASTO|GASTOS|DEBIT|MONEY OUT|PAID OUT|WITHDRAWALS|支出|借方金额",
    "credit": "ABONO|ABONOS|HABER|CREDITO|INGRESO|INGRESOS|CREDIT|MONEY IN|PAID IN|DEPOSITS|收入|存入|贷方金额",
    "balance": "SALDO|SALDO POSTERIOR|SALDO CONTABLE|SALDO TRAS LA OPERACION|BALANCE|RUNNING BALANCE|余额|账户余额",
    "currency": "DIVISA|MONEDA|CURRENCY|CCY|币种",
    "reference": "REFERENCIA|N. OPERACION|NUMERO DE OPERACION|NUM. OPERACION|ID OPERACION|REFERENCE|TRANSACTION ID|"
                 "交易流水号|流水号",
}
_SYNONYMS = {name: field for field, names in _NAMES.items() for name in names.split("|")}


@dataclass(frozen=True)
class Layout:
    """`columns`: {campo: número de columna, desde 0}. `header_row`: índice desde 0, o -1 si no hay cabecera."""
    header_row: int
    columns: dict[str, int] = field(default_factory=dict)
    date_order: str = "dmy"
    decimal: str = ","
    invert: bool = False  # extractos de tarjeta que dan las compras en positivo

    @property
    def complete(self) -> bool:
        used = list(self.columns.values())
        return {"date", "concept"} <= self.columns.keys() and len(set(used)) == len(used) and \
            (("amount" in self.columns) != bool({"debit", "credit"} & self.columns.keys()))

    def to_json(self) -> dict:
        data = asdict(self)
        del data["header_row"]  # varía de un documento a otro; se localiza por la huella
        return data


def from_json(data: dict, header_row: int) -> Layout:
    return Layout(header_row=header_row, **data)


def _header_name(cell: Cell) -> str:
    if not isinstance(cell, str):
        return ""
    name = re.sub(r"\(.*?\)|（.*?）|€|\bEUR\b|\bEUROS\b", " ", normalize(cell))
    return " ".join(name.split()).strip(" .:*")


def guess_columns(row: list[Cell]) -> dict[str, int]:
    """Solo nombres conocidos exactos. Los demás los asigna el usuario."""
    columns: dict[str, int] = {}
    for index, cell in enumerate(row):
        if found := _SYNONYMS.get(_header_name(cell)):
            if found in columns and found == "concept":
                found = "detail"
            columns.setdefault(found, index)
    if "date" not in columns and "booking_date" in columns:
        columns["date"] = columns.pop("booking_date")
    if "concept" not in columns and "detail" in columns:
        columns["concept"] = columns.pop("detail")
    if "amount" in columns:
        columns.pop("debit", None), columns.pop("credit", None)
    return columns


def signature(row: list[Cell]) -> str | None:
    """Huella de una cabecera. None si la fila no puede serlo."""
    names = [normalize(c) if isinstance(c, str) else "" for c in row]
    while names and not names[-1]:
        names.pop()
    if sum(bool(n) for n in names) < 3:
        return None
    return hashlib.sha256("\x1f".join(names).encode()).hexdigest()


def layout_signature(sheet: Sheet, layout: Layout) -> str:
    if layout.header_row < 0:
        width = max(map(len, sheet.rows), default=0)
        return hashlib.sha256(f"no header {width}".encode()).hexdigest()
    return signature(sheet.rows[layout.header_row]) or ""


def guess(raw: RawFile) -> tuple[int, Layout]:
    """Hoja y disposición más probables. Puede estar incompleta: entonces la termina el usuario."""
    best = (0, 0, Layout(header_row=-1))
    for number, sheet in enumerate(raw.sheets):
        for index, row in enumerate(sheet.rows[:HEADER_ROWS]):
            columns = guess_columns(row)
            layout = Layout(index, columns)
            score = len(columns) + 10 * layout.complete
            if len(columns) >= 2 and score > best[0]:
                best = (score, number, layout)
    _, number, layout = best
    if layout.header_row < 0:
        for number, sheet in enumerate(raw.sheets):
            for index, row in enumerate(sheet.rows[:HEADER_ROWS]):
                following = sheet.rows[index + 1] if index + 1 < len(sheet.rows) else []
                if signature(row) and not any(parse_date(c, "dmy") for c in row) and \
                        any(parse_date(c, o) for c in following for o in ("dmy", "mdy")):
                    return number, Layout(index)
        return 0, layout
    return number, guess_formats(raw.sheets[number], layout)[0]


def guess_formats(sheet: Sheet, layout: Layout) -> tuple[Layout, list[str]]:
    """Orden de fecha y separador decimal deducidos de los datos, y cuáles siguen siendo ambiguos."""
    def cells(*fields: str) -> list[Cell]:
        indexes = [layout.columns[f] for f in fields if f in layout.columns]
        return [row[i] for row in sheet.rows[layout.header_row + 1:] for i in indexes if i < len(row)]

    # Los pies de página («Total», avisos legales) no son datos.
    dates = [c for c in cells("date", "booking_date") if any(parse_date(c, o) for o in ("dmy", "mdy", "ymd"))]
    amounts = [c for c in cells("amount", "debit", "credit", "balance")
               if any(possible_decimals([c])) and c is not None]
    orders, decimals = possible_date_orders(dates), possible_decimals(amounts)
    ambiguous = [name for name, options in (("date_order", orders), ("decimal", decimals)) if len(options) > 1]
    return replace(layout, date_order=orders[0] if orders else layout.date_order,
                   decimal=decimals[0] if decimals else layout.decimal), ambiguous


def find_header(raw: RawFile, signatures: set[str]) -> tuple[int, int, str] | None:
    """(hoja, fila, huella) de la primera cabecera ya conocida."""
    for number, sheet in enumerate(raw.sheets):
        for index, row in enumerate(sheet.rows[:HEADER_ROWS]):
            if (found := signature(row)) and found in signatures:
                return number, index, found
    return None


def identifiers(sheet: Sheet, header_row: int) -> tuple[set[str], set[str]]:
    """IBAN y terminaciones de tarjeta escritos *antes* de la tabla. Dentro de ella serían los de otras personas."""
    ibans, cards = set(), set()
    for row in sheet.rows[:max(header_row, 0)]:
        for cell in row:
            if not isinstance(cell, str):
                continue
            text = normalize(cell)
            for m in re.finditer(r"\b[A-Z]{2}\d{2}(?:[ -]?[A-Z0-9]{2,4}){3,8}\b", text):
                words = m[0].split(" ")
                for end in range(len(words), 0, -1):  # puede llevar pegada la palabra siguiente
                    try:
                        ibans.add(normalize_iban(" ".join(words[:end])))
                        break
                    except AppError:
                        pass
            cards.update(re.findall(r"(?:[*X•·]{2,}[ -]*)+(\d{4})\b", text))
    return ibans, cards


