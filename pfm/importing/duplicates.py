"""Detección de duplicados. Ante la duda, «posible»: decide el usuario."""
import hashlib
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import Decimal
from difflib import SequenceMatcher

from ..core.enums import DuplicateStatus

WINDOW = timedelta(days=5)  # cuánto puede bailar la fecha de un mismo movimiento
SIMILAR = 0.6


def fingerprint(ledger: str, day: date, amount: Decimal, concept: str) -> str:
    """`ledger`: la cuenta o, en las de crédito, la tarjeta. `concept`: ya normalizado."""
    return hashlib.sha256(f"{ledger}|{day}|{amount:.4f}|{concept}".encode()).hexdigest()


@dataclass
class Entry:
    """Un movimiento ya guardado o una fila nueva. `periods`: fechas de los documentos donde aparece."""
    key: object
    ledger: str
    day: date
    amount: Decimal
    concept: str
    fingerprint: str
    balance: Decimal | None = None
    reference: str | None = None
    manual: bool = False
    periods: list[tuple[date, date]] = field(default_factory=list)


@dataclass(frozen=True)
class Match:
    status: DuplicateStatus
    confidence: Decimal
    of: object = None


@dataclass(frozen=True)
class Statement:
    """Periodo y saldos de un documento, para saber si continúa a otro sin solaparse."""
    ledger: str
    start: date
    end: date
    opening: Decimal | None
    closing: Decimal | None


def find_duplicates(files: list[list[Entry]], stored: list[Entry], statements: list[Statement | None] = (),
                    stored_statements: list[Statement] = ()) -> dict[object, Match]:
    """Compara cada documento con lo guardado y con los documentos anteriores de la misma importación.

    `statements`: el de cada archivo, en el mismo orden.
    """
    known = list(stored_statements)
    pool = _Pool()
    for entry in stored:
        pool.add(entry)
    results: dict[object, Match] = {}
    for number, rows in enumerate(files):
        current = statements[number] if number < len(statements) else None
        fresh = _compare(rows, pool, results, _limits(current, known))
        if current:
            known.append(current)
        for entry in fresh:
            pool.add(entry)
    return results


def _limits(current: Statement | None, known: list[Statement]) -> tuple[date, date]:
    """Fechas entre las que puede haber repetidos.

    Si el saldo inicial es justo el final del extracto anterior, uno sigue al otro y nada del anterior se repite,
    aunque haya compras idénticas en días cercanos. Lo mismo, al revés, con el extracto posterior.
    """
    first, last = date.min, date.max
    for other in known if current else ():
        if other.ledger != current.ledger:
            continue
        if None not in (current.opening, other.closing) and current.opening == other.closing and \
                other.end <= current.start:
            first = max(first, other.end + timedelta(days=1))
        if None not in (current.closing, other.opening) and current.closing == other.opening and \
                current.end <= other.start:
            last = min(last, other.start - timedelta(days=1))
    return first, last


class _Pool:
    def __init__(self):
        self.by_amount: dict[tuple[str, Decimal], list[Entry]] = defaultdict(list)
        # Aparte: si el usuario corrigió la fecha o el importe, la huella sigue siendo la del documento.
        self.by_fingerprint: dict[str, list[Entry]] = defaultdict(list)

    def add(self, entry: Entry) -> None:
        self.by_amount[entry.ledger, entry.amount].append(entry)
        self.by_fingerprint[entry.fingerprint].append(entry)


def _compare(rows: list[Entry], pool: _Pool, results: dict[object, Match], limits: tuple[date, date]) -> list[Entry]:
    """Cada movimiento guardado se empareja como mucho con una fila: así se cuentan bien las compras idénticas."""
    claimed: set[int] = set()

    def free(entries: list[Entry]) -> list[Entry]:
        return [e for e in entries if id(e) not in claimed and (e.manual or limits[0] <= e.day <= limits[1])]

    def candidates(row: Entry) -> list[Entry]:
        return free(pool.by_amount.get((row.ledger, row.amount), []))

    def identical(row: Entry) -> list[Entry]:
        return free(pool.by_fingerprint.get(row.fingerprint, []))

    def pair(row: Entry, other: Entry, status: DuplicateStatus, confidence) -> None:
        claimed.add(id(other))
        results[row.key] = Match(status, Decimal(str(round(confidence, 2))), other.key)
        if status is DuplicateStatus.CONFIRMED:
            other.periods.extend(row.periods)

    # 1. Mismo identificador bancario. Hay bancos que repiten el mismo en muchas filas: entonces no identifica nada.
    references = Counter(r.reference for r in rows if r.reference)
    for row in rows:
        if row.reference and references[row.reference] == 1:
            same = [c for c in candidates(row) if c.reference == row.reference and abs(c.day - row.day) <= WINDOW]
            if len(same) == 1:
                pair(row, same[0], DuplicateStatus.CONFIRMED, 100)

    # 2. Misma huella y mismo saldo posterior.
    for row in rows:
        if row.key not in results and row.balance is not None:
            for other in identical(row):
                if other.balance == row.balance:
                    pair(row, other, DuplicateStatus.CONFIRMED, 100)
                    break

    # 3. Misma huella. Seguro solo si ambos documentos cubren el día entero: el primero y el último pueden no hacerlo.
    for row in rows:
        if row.key not in results:
            for other in identical(row)[:1]:
                different = None not in (row.balance, other.balance)  # aquí, los saldos no coinciden
                whole = _covers(row.periods, row.day) and _covers(other.periods, row.day)
                sure = whole and not different
                pair(row, other, DuplicateStatus.CONFIRMED if sure else DuplicateStatus.POSSIBLE,
                     95 if sure else 60 if different else 80)

    # 4. Mismo importe, fechas próximas y texto parecido. Primero las parejas más cercanas en el tiempo.
    pairs = []
    for number, row in enumerate(rows):
        if row.key in results:
            continue
        for other in candidates(row):
            distance = abs(other.day - row.day)
            if distance <= WINDOW:
                likeness = max(similarity(row.concept, other.concept), SIMILAR if other.manual else 0)
                if likeness >= SIMILAR:
                    pairs.append((distance, -likeness, number, len(pairs), other))
    for _, negative, number, _, other in sorted(pairs, key=lambda p: p[:4]):
        row, likeness = rows[number], -negative
        if row.key not in results and id(other) not in claimed:
            changed = other.day == row.day or (row.reference is not None and row.reference == other.reference)
            pair(row, other, DuplicateStatus.UPDATE if changed and not other.manual else DuplicateStatus.POSSIBLE,
                 likeness * 70)

    fresh = []
    for row in rows:
        if row.key not in results:
            results[row.key] = Match(DuplicateStatus.NEW, Decimal(100))
        if results[row.key].status is not DuplicateStatus.CONFIRMED:
            fresh.append(row)
    return fresh


def _covers(periods: list[tuple[date, date]], day: date) -> bool:
    return any(start < day < end for start, end in periods)


def similarity(a: str, b: str) -> float:
    if a and b and (a in b or b in a):
        return 0.9
    return SequenceMatcher(None, a, b, autojunk=False).ratio()
