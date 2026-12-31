"""Presupuesto frente a gasto."""
from dataclasses import dataclass
from decimal import Decimal

from ..core.enums import BudgetPeriod
from .totals import ZERO, Fact, Flow

DEFAULT_ALERTS = (70, 90, 100)


@dataclass(frozen=True)
class BudgetState:
    budget_id: int
    category_id: int | None
    user_id: int | None
    period: str
    amount: Decimal
    spent: Decimal
    alerts: tuple[int, ...] = DEFAULT_ALERTS

    @property
    def remaining(self) -> Decimal:
        return self.amount - self.spent

    @property
    def used(self) -> Decimal:
        """Porcentaje usado. Un presupuesto de cero se agota con el primer céntimo."""
        if self.amount:
            return self.spent / self.amount * 100
        return Decimal(100 if self.spent > 0 else 0)

    @property
    def alert(self) -> int | None:
        """El umbral más alto alcanzado."""
        return max((a for a in self.alerts if self.used >= a), default=None)


def spent(facts: list[Fact], period: str, year: int, month: int, category_id: int | None, parents: dict[int, int]) -> Decimal:
    """En el mes, o en todo el año. Una categoría incluye sus subcategorías."""
    return sum((f.amount for f in facts if f.flow == Flow.EXPENSE and f.month[0] == year
                and (period == BudgetPeriod.ANNUAL or f.month[1] == month)
                and (category_id is None or category_id in (f.category_id, parents.get(f.category_id)))), ZERO)
