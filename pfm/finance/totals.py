"""De movimientos a cifras. Todos los informes salen de los mismos «hechos», así que no pueden contradecirse."""
from collections import defaultdict
from collections.abc import Callable, Hashable, Iterable
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from enum import StrEnum

from ..core.enums import Ownership, TransactionType
from .periods import Month, month_of, prorate, split

ZERO = Decimal(0)


class Flow(StrEnum):
    EXPENSE = "expense"
    INCOME = "income"
    SAVED = "saved"  # traspasado a cuentas de ahorro; no es un gasto
    CASH = "cash"  # sacado del cajero; no es un gasto


class Basis(StrEnum):
    REAL = "real"  # en la fecha del pago
    NORMALIZED = "normalized"  # repartido entre los meses del periodo al que corresponde


@dataclass(frozen=True)
class Scope:
    """Familia entera, la parte de una persona, o solo lo conjunto y compartido."""
    user_id: int | None = None
    joint: bool = False


@dataclass(frozen=True)
class Movement:
    id: int
    day: date
    amount: Decimal  # ya en la moneda del informe
    type: str
    account_id: int
    category_id: int | None = None
    merchant_id: int | None = None
    ownership: str = Ownership.JOINT
    shares: tuple[tuple[int, Decimal], ...] = ()  # (persona, peso), en orden fijo
    accrual: tuple[date, date] | None = None
    to_savings: bool = False  # el movimiento está en la propia cuenta de ahorro
    linked: bool = False


@dataclass(frozen=True)
class Fact:
    """Una cantidad en un mes. Positiva: más gasto (o ingreso, o ahorro). Un reembolso es un gasto negativo."""
    movement_id: int
    month: Month
    flow: Flow
    amount: Decimal
    category_id: int | None = None
    merchant_id: int | None = None


@dataclass
class Totals:
    income: Decimal = ZERO
    expense: Decimal = ZERO
    saved: Decimal = ZERO
    cash: Decimal = ZERO

    @property
    def balance(self) -> Decimal:
        """Lo que queda: ingresos menos gastos."""
        return self.income - self.expense

    @property
    def rate(self) -> Decimal | None:
        return self.balance / self.income * 100 if self.income > 0 else None


def _flow(m: Movement) -> tuple[Flow, Decimal] | None:
    match m.type:
        case TransactionType.EXPENSE | TransactionType.REFUND:
            return Flow.EXPENSE, -m.amount
        case TransactionType.INCOME:
            return Flow.INCOME, m.amount
        case TransactionType.CASH_WITHDRAWAL:
            return (Flow.CASH, -m.amount) if m.amount < 0 else None  # la entrada en efectivo es la otra mitad
        case TransactionType.SAVINGS:
            if m.to_savings:
                return None if m.linked else (Flow.SAVED, m.amount)
            return Flow.SAVED, -m.amount
    return None  # transferencias internas y pagos de tarjeta: no son gasto ni ingreso


def _part(m: Movement, amount: Decimal, scope: Scope, places: int) -> Decimal:
    if scope.joint:
        return ZERO if m.ownership == Ownership.INDIVIDUAL else amount
    if scope.user_id is None or not m.shares:
        return amount
    parts = split(amount, [weight for _, weight in m.shares], places)
    return sum((p for (user, _), p in zip(m.shares, parts) if user == scope.user_id), ZERO)


def facts(movements: Iterable[Movement], scope: Scope = Scope(), basis: Basis = Basis.REAL, places: int = 2) -> list[Fact]:
    result = []
    for m in movements:
        if (flow := _flow(m)) is None:
            continue
        amount = _part(m, flow[1], scope, places)
        if not amount:
            continue
        months = prorate(amount, *m.accrual, places) if basis == Basis.NORMALIZED and m.accrual else {month_of(m.day): amount}
        result += [Fact(m.id, month, flow[0], part, m.category_id, m.merchant_id) for month, part in months.items()]
    return result


def totals(items: Iterable[Fact]) -> Totals:
    result = Totals()
    for f in items:
        setattr(result, f.flow, getattr(result, f.flow) + f.amount)
    return result


def group[K: Hashable](items: Iterable[Fact], key: Callable[[Fact], K], flow: Flow = Flow.EXPENSE) -> dict[K, Decimal]:
    result: dict[K, Decimal] = defaultdict(lambda: ZERO)
    for f in items:
        if f.flow == flow:
            result[key(f)] += f.amount
    return dict(result)


def by_month(items: Iterable[Fact]) -> dict[Month, Totals]:
    result: dict[Month, Totals] = defaultdict(Totals)
    for f in items:
        setattr(result[f.month], f.flow, getattr(result[f.month], f.flow) + f.amount)
    return dict(result)
