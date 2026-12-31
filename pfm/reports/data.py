"""Lo que va en los informes, sin idioma. Los tres archivos salen de este mismo objeto."""
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal

from ..db.models import (Account, Card, ExchangeRate, RecurringExpense, ScheduledPayment, Transaction, Transfer, User)
from ..finance.budgets import BudgetState
from ..finance.periods import Month
from ..finance.totals import Basis, Fact, Flow
from ..services.finance import Snapshot


@dataclass
class ReportData:
    when: datetime  # hora local
    today: date
    version: str
    snapshot: Snapshot
    names: dict[str, dict[int, str]]  # {idioma: {categoría: nombre}}
    transactions: list[Transaction]
    links: list[Transfer]
    proposed: int  # vínculos por confirmar
    recurring: list[RecurringExpense]
    payments: list[ScheduledPayment]
    budgets: dict[Month, list[BudgetState]]
    accounts: list[Account]
    cards: dict[int, Card]
    users: list[User]
    rates: list[ExchangeRate]
    real: list[Fact] = field(init=False)
    normalized: list[Fact] = field(init=False)

    def __post_init__(self):
        self.real = self.snapshot.ledger.facts()
        self.normalized = self.snapshot.ledger.facts(basis=Basis.NORMALIZED)
        self.amounts = {m.id: m.amount for m in self.snapshot.ledger.movements}  # en la moneda principal

    @property
    def last_month(self) -> Month | None:
        return max(self.snapshot.active, default=None)

    def spent_by_year(self, key) -> dict[object, dict[int, Decimal]]:
        """{clave: {año: gasto}}, de mayor a menor en el último año. El orden no depende del idioma."""
        result: dict = defaultdict(lambda: defaultdict(Decimal))
        for f in self.real:
            if f.flow == Flow.EXPENSE:
                result[key(f)][f.month[0]] += f.amount
        last = self.snapshot.years[0] if self.snapshot.years else 0
        return dict(sorted(result.items(), key=lambda x: (-x[1].get(last, 0), -sum(x[1].values()), x[0] is None, x[0] or 0)))
