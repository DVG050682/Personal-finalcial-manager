"""De un archivo a filas de celdas. El formato se reconoce por el contenido: muchos «.xls» de banco son HTML o CSV."""
import csv
import hashlib
import io
import re
import zipfile
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from html.parser import HTMLParser
from pathlib import Path

from python_calamine import CalamineError, CalamineWorkbook, PasswordError

from ..core.enums import FileFormat
from ..core.errors import AppError

type Cell = str | Decimal | date | None
MAX_BYTES = 50_000_000


@dataclass(frozen=True)
class Sheet:
    name: str
    rows: list[list[Cell]]


@dataclass(frozen=True)
class RawFile:
    path: Path
    sha256: str
    format: FileFormat
    sheets: list[Sheet]


def read_file(path: Path) -> RawFile:
    data = path.read_bytes()
    if not data.strip():
        raise AppError("error.file_empty")
    if len(data) > MAX_BYTES:
        raise AppError("error.file_too_big")
    if data.startswith(b"%PDF"):
        raise AppError("error.file_pdf")
    if data.startswith((b"PK\x03\x04", b"\xd0\xcf\x11\xe0")):
        format, sheets = _workbook(data)
    else:
        text = decode(data)
        if re.search(r"<(html|table)\b", text[:5000], re.IGNORECASE):
            format, sheets = FileFormat.XLS, _html(text)
        else:
            format = FileFormat.TXT if path.suffix.lower() == ".txt" else FileFormat.CSV
            sheets = [Sheet("", _csv(text))]
    if not any(cell is not None for sheet in sheets for row in sheet.rows for cell in row):
        raise AppError("error.file_empty")
    return RawFile(path, hashlib.sha256(data).hexdigest(), format, sheets)


def _workbook(data: bytes) -> tuple[FileFormat, list[Sheet]]:
    format = FileFormat.XLS
    try:
        if data.startswith(b"PK"):
            names = zipfile.ZipFile(io.BytesIO(data)).namelist()
            format = FileFormat.ODS if "content.xml" in names else FileFormat.XLSX
        book = CalamineWorkbook.from_filelike(io.BytesIO(data))
        sheets = [Sheet(name, [[_cell(c) for c in row] for row in
                               book.get_sheet_by_name(name, load_merged_cells=False).to_python(skip_empty_area=False)])
                  for name in book.sheet_names]
    except PasswordError as e:
        raise AppError("error.file_password") from e
    except (CalamineError, zipfile.BadZipFile) as e:
        raise AppError("error.file_unreadable") from e
    return format, sheets


def _cell(value) -> Cell:
    if isinstance(value, bool) or value is None:
        return None if value is None else str(value)
    if isinstance(value, (int, float)):
        # Excel guarda coma flotante. repr() da el decimal más corto que la representa: 12.34 y no 12.339999…
        return Decimal(repr(value)).normalize() if value == value and abs(value) != float("inf") else None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if isinstance(value, (time, timedelta)):
        return str(value)
    return _clean(str(value))


def _clean(text: str) -> str | None:
    return " ".join(text.split()) or None


def decode(data: bytes) -> str:
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        return data.decode("utf-16", errors="replace")
    for encoding in ("utf-8-sig", "gb18030" if _looks_chinese(data) else "cp1252"):
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            pass
    return data.decode("latin-1")


def _looks_chinese(data: bytes) -> bool:
    """Los textos en GB18030 llevan las letras no ASCII por parejas; en los occidentales suelen ir sueltas."""
    runs = re.findall(rb"[\x80-\xff]+", data[:20000])
    return bool(runs) and sum(len(r) >= 4 for r in runs) > len(runs) / 2


def _csv(text: str) -> list[list[Cell]]:
    """El separador es el que divide más líneas en el mismo número de columnas."""
    best: tuple[int, list[list[str]]] = (0, [])
    for delimiter in ";\t,|":
        try:
            rows = list(csv.reader(io.StringIO(text, newline=""), delimiter=delimiter))
        except csv.Error:
            continue
        widths = [len(r) for r in rows if len(r) > 1]
        score = max((widths.count(w) for w in set(widths) if w >= 3), default=0)
        if score > best[0]:
            best = (score, rows)
    if not best[0]:
        raise AppError("error.file_unreadable")
    return [[_clean(c) for c in row] for row in best[1]]


class _Tables(HTMLParser):
    def __init__(self):
        super().__init__()
        self.rows: list[list[Cell]] = []
        self._cell: list[str] | None = None

    def handle_starttag(self, tag, attrs):
        if tag == "tr":
            self._end_cell()
            self.rows.append([])
        elif tag in ("td", "th"):
            self._end_cell()
            self._cell = []

    def handle_endtag(self, tag):
        if tag in ("td", "th", "tr", "table"):
            self._end_cell()

    def handle_data(self, data):
        if self._cell is not None:
            self._cell.append(data)

    def _end_cell(self):
        if self._cell is not None:
            if not self.rows:
                self.rows.append([])
            self.rows[-1].append(_clean("".join(self._cell)))
            self._cell = None


def _html(text: str) -> list[Sheet]:
    parser = _Tables()
    parser.feed(text)
    parser.close()
    return [Sheet("", parser.rows)]
