"""Comparaciones entre años, establecimientos y estadísticas."""
from collections import defaultdict
from collections.abc import Callable, Hashable, Iterable
from dataclasses import dataclass, field
from decimal import Decimal

from .totals import ZERO, Fact, Flow, Totals, group, totals

ALL_MONTHS = tuple(range(1, 13))


@dataclass(frozen=True)
class Line[K]:
    key: K
    before: Decimal
    now: Decimal

    @property
    def change(self) -> Decimal:
        return self.now - self.before

    @property
    def percent(self) -> Decimal | None:
        """Sin sentido si antes no había nada o el valor era negativo."""
        return self.change / self.before * 100 if self.before > 0 else None


@dataclass
class Comparison:
    before: int
    now: int
    months: tuple[int, ...]  # los que se han comparado
    missing: dict[int, list[int]]  # {año: meses sin ningún movimiento}
    totals: list[Line[str]] = field(default_factory=list)
    by_month: list[Line[int]] = field(default_factory=list)
    by_category: list[Line[int | None]] = field(default_factory=list)
    by_subcategory: list[Line[int | None]] = field(default_factory=list)
    by_merchant: list[Line[int | None]] = field(default_factory=list)

    @property
    def partial(self) -> bool:
        """Se están comparando meses que en alguno de los dos años no tienen datos."""
        return any(set(months) & set(self.months) for months in self.missing.values())


def _lines[K: Hashable](before: dict[K, Decimal], now: dict[K, Decimal]) -> list[Line[K]]:
    keys = [*now, *(k for k in before if k not in now)]
    lines = [Line(k, before.get(k, ZERO), now.get(k, ZERO)) for k in keys]
    return sorted(lines, key=lambda x: (-max(x.now, x.before), str(x.key)))


def equivalent_months(active: set[tuple[int, int]], before: int, now: int) -> tuple[int, ...]:
    return tuple(m for m in ALL_MONTHS if (before, m) in active and (now, m) in active)


def compare(facts: list[Fact], active: set[tuple[int, int]], before: int, now: int, parents: dict[int, int],
            months: tuple[int, ...] = ALL_MONTHS, recurring: set[int] = frozenset()) -> Comparison:
    """`active`: meses con algún movimiento real. `recurring`: movimientos de gastos recurrentes."""
    missing = {y: [m for m in ALL_MONTHS if (y, m) not in active] for y in (before, now)}
    result = Comparison(before, now, months, missing)
    a, b = ([f for f in facts if f.month[0] == y and f.month[1] in months] for y in (before, now))
    ta, tb = totals(a), totals(b)
    fixed = [sum((f.amount for f in side if f.flow == Flow.EXPENSE and f.movement_id in recurring), ZERO) for side in (a, b)]
    result.totals = [Line("income", ta.income, tb.income), Line("expense", ta.expense, tb.expense),
                     Line("recurring", *fixed), Line("variable", ta.expense - fixed[0], tb.expense - fixed[1]),
                     Line("balance", ta.balance, tb.balance), Line("saved", ta.saved, tb.saved)]
    by = lambda key: _lines(group(a, key), group(b, key))
    monthly = {x.key: x for x in by(lambda f: f.month[1])}
    result.by_month = [monthly.get(m, Line(m, ZERO, ZERO)) for m in months]
    result.by_category = by(lambda f: parents.get(f.category_id, f.category_id))
    result.by_subcategory = by(lambda f: f.category_id)
    result.by_merchant = [x for x in by(lambda f: f.merchant_id) if x.key is not None]
    return result


@dataclass(frozen=True)
class Usage:
    """Lo gastado en algo (una categoría, un comercio) en un año."""
    total: Decimal = ZERO
    count: int = 0  # compras; los reembolsos restan importe, pero no son compras
    months: dict[int, Decimal] = field(default_factory=dict)

    @property
    def average(self) -> Decimal:
        return self.total / self.count if self.count else ZERO


def usage[K: Hashable](facts: Iterable[Fact], key: Callable[[Fact], K]) -> dict[tuple[K, int], Usage]:
    """{(clave, año): uso}. Solo gastos."""
    months: dict = defaultdict(lambda: defaultdict(lambda: ZERO))
    bought: dict = defaultdict(set)
    for f in facts:
        if f.flow == Flow.EXPENSE:
            index = key(f), f.month[0]
            months[index][f.month[1]] += f.amount
            if f.amount > 0:
                bought[index].add(f.movement_id)
    return {i: Usage(sum(m.values(), ZERO), len(bought[i]), dict(sorted(m.items()))) for i, m in months.items()}


@dataclass(frozen=True)
class Statistics:
    totals: Totals
    months: int  # con movimientos
    average_expense: Decimal
    average_income: Decimal
    highest: tuple[int, Decimal] | None  # mes de más gasto
    lowest: tuple[int, Decimal] | None


def statistics(facts: list[Fact], active: set[tuple[int, int]], year: int) -> Statistics:
    """La media es por mes con datos: en marzo, dividir entre doce engañaría."""
    mine = [f for f in facts if f.month[0] == year]
    count = len({m for y, m in active if y == year}) or 1
    result, spent = totals(mine), group(mine, lambda f: f.month[1])
    known = {m: spent.get(m, ZERO) for y, m in active if y == year}
    order = sorted(known.items(), key=lambda x: (x[1], x[0]))
    return Statistics(result, len(known), result.expense / count, result.income / count,
                      order[-1] if order else None, order[0] if order else None)
