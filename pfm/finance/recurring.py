"""Reconocer gastos que se repiten y el pago real de cada uno."""
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from statistics import median

from ..classification.rules import contains
from ..core.enums import FrequencyUnit

# (unidad, cada cuántas, días mínimo y máximo entre pagos, pagos necesarios)
_RHYTHMS = ((FrequencyUnit.WEEK, 1, 6, 8, 5), (FrequencyUnit.MONTH, 1, 26, 35, 3), (FrequencyUnit.MONTH, 2, 55, 66, 3),
            (FrequencyUnit.MONTH, 3, 84, 97, 3), (FrequencyUnit.MONTH, 6, 175, 190, 2), (FrequencyUnit.YEAR, 1, 355, 375, 2))


@dataclass(frozen=True)
class Payment:
    id: int
    day: date
    amount: Decimal  # positivo
    currency: str
    concept: str
    key: str
    account_id: int
    card_id: int | None = None
    category_id: int | None = None
    merchant_id: int | None = None


@dataclass(frozen=True)
class Suggestion:
    concept: str
    amount: Decimal
    estimate: bool
    unit: FrequencyUnit
    interval: int
    last: Payment
    count: int


def suggest(payments: Iterable[Payment], today: date) -> list[Suggestion]:
    """Pagos con ritmo regular e importe parecido, que sigan vivos."""
    groups = defaultdict(list)
    for p in payments:
        groups[p.key, p.account_id, p.card_id, p.currency].append(p)
    result = []
    for items in groups.values():
        items.sort(key=lambda p: p.day)
        gaps = [(b.day - a.day).days for a, b in zip(items, items[1:])]
        middle = median(p.amount for p in items)
        if not middle or any(abs(p.amount - middle) > middle * Decimal("0.35") for p in items):
            continue
        for unit, interval, low, high, needed in _RHYTHMS:
            if len(items) >= needed and all(low <= g <= high for g in gaps):
                if (today - items[-1].day).days <= high * 1.5:
                    same = len({p.amount for p in items[-3:]}) == 1
                    result.append(Suggestion(items[-1].concept, items[-1].amount if same else Decimal(middle).quantize(Decimal("0.01")),
                                             not same, unit, interval, items[-1], len(items)))
                break
    return sorted(result, key=lambda s: -s.amount)


@dataclass(frozen=True)
class Due:
    day: date
    amount: Decimal
    currency: str
    concept: str  # normalizado
    estimate: bool = False
    weekly: bool = False
    account_id: int | None = None
    category_id: int | None = None
    merchant_id: int | None = None


def candidates(due: Due, payments: Iterable[Payment], margin: Decimal | None = None) -> list[Payment]:
    """Movimientos que pueden ser ese pago, el más probable primero."""
    margin = margin if margin is not None else Decimal("0.35") if due.estimate else Decimal("0.02")
    window = timedelta(days=3 if due.weekly else 12)
    found = [p for p in payments if p.currency == due.currency and abs(p.day - due.day) <= window
             and abs(p.amount - due.amount) <= due.amount * margin and due.account_id in (None, p.account_id)]
    return sorted(found, key=lambda p: (not identified(due, p), abs(p.amount - due.amount), abs(p.day - due.day), p.id))


def identified(due: Due, payment: Payment) -> bool:
    """El texto o el comercio dicen que es ese pago; la cifra sola no basta."""
    return due.merchant_id is not None and due.merchant_id == payment.merchant_id or \
        len(due.concept) > 2 and contains(payment.concept, due.concept) or payment.key == due.concept


def match(due: Due, payments: Iterable[Payment]) -> Payment | None:
    """Solo si no hay duda: uno, y reconocido."""
    sure = [p for p in candidates(due, payments) if identified(due, p)]
    return sure[0] if len(sure) == 1 else None
