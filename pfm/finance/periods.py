"""Meses, repeticiones y reparto exacto de importes."""
from calendar import monthrange
from collections.abc import Iterator
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal

from ..core.enums import FrequencyUnit

type Month = tuple[int, int]  # (año, mes)


def month_of(day: date) -> Month:
    return day.year, day.month


def next_month(month: Month, count: int = 1) -> Month:
    index = month[0] * 12 + month[1] - 1 + count
    return index // 12, index % 12 + 1


def month_range(first: Month, last: Month) -> list[Month]:
    result = []
    while first <= last:
        result.append(first)
        first = next_month(first)
    return result


def add_months(day: date, count: int) -> date:
    """31 de enero + 1 mes = 28 o 29 de febrero."""
    year, month = next_month(month_of(day), count)
    return date(year, month, min(day.day, monthrange(year, month)[1]))


def step(day: date, unit: str, interval: int, times: int = 1) -> date:
    """Siempre desde la primera fecha, para que un pago del día 31 no se quede para siempre en el 28."""
    if unit == FrequencyUnit.WEEK:
        return day + timedelta(weeks=interval * times)
    return add_months(day, interval * times * (12 if unit == FrequencyUnit.YEAR else 1))


def occurrences(first: date, unit: str, interval: int, until: date, end: date | None = None) -> Iterator[tuple[date, date]]:
    """Fechas de pago y último día del periodo que cubre cada una."""
    limit, times = min(until, end or until), 0
    while (day := step(first, unit, interval, times)) <= limit:
        times += 1
        yield day, step(first, unit, interval, times) - timedelta(days=1)


def split(amount: Decimal, weights: list[Decimal | int], places: int = 2) -> list[Decimal]:
    """Reparto proporcional redondeado cuya suma es exactamente `amount`."""
    total, used, done, parts = sum(weights), Decimal(0), Decimal(0), []
    quantum = min(Decimal(1).scaleb(-places), Decimal(1).scaleb(amount.normalize().as_tuple().exponent))
    for weight in weights:
        used += weight
        target = (amount * used / total).quantize(quantum, ROUND_HALF_UP)
        parts.append(target - done)
        done = target
    return parts


def prorate(amount: Decimal, start: date, end: date, places: int = 2) -> dict[Month, Decimal]:
    """Reparte un importe entre los meses del periodo.

    Si son meses completos (1 de enero a 31 de diciembre, o 15 de marzo a 14 de marzo), a partes iguales, empezando por el
    mes del primer día. Si no, según los días de cada mes.
    """
    count = (end.year - start.year) * 12 + end.month - start.month + 1
    for months in (count, count - 1):
        if months > 0 and add_months(start, months) == end + timedelta(days=1):
            keys = [next_month(month_of(start), n) for n in range(months)]
            return dict(zip(keys, split(amount, [1] * months, places)))
    keys = month_range(month_of(start), month_of(end))
    days = [(min(end, date(y, m, monthrange(y, m)[1])) - max(start, date(y, m, 1))).days + 1 for y, m in keys]
    return dict(zip(keys, split(amount, days, places)))
