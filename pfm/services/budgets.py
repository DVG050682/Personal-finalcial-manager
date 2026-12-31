"""Presupuestos con vigencia: cambiarlos no altera la comparación de los periodos pasados."""
from calendar import monthrange
from collections.abc import Iterable
from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from ..core.currencies import CURRENCIES
from ..core.enums import BudgetPeriod, CategoryKind
from ..core.errors import AppError
from ..db.engine import Database
from ..db.models import Budget, BudgetAlert, Category
from ..finance.budgets import DEFAULT_ALERTS, BudgetState, spent
from ..finance.periods import Month
from ..finance.totals import Basis, Scope
from .finance import Ledger
from .settings import SettingsService


def _start(period: str, day: date) -> date:
    return date(day.year, 1 if period == BudgetPeriod.ANNUAL else day.month, 1)


class BudgetService:
    def __init__(self, db: Database, settings: SettingsService):
        self._db, self._settings = db, settings

    @staticmethod
    def _same(s: Session, category_id: int | None, user_id: int | None, period: str, currency: str) -> list[Budget]:
        return list(s.scalars(select(Budget).options(selectinload(Budget.alerts)).where(
            Budget.category_id.is_(None) if category_id is None else Budget.category_id == category_id,
            Budget.user_id.is_(None) if user_id is None else Budget.user_id == user_id,
            Budget.period == period, Budget.currency == currency).order_by(Budget.valid_from)))

    def save(self, category_id: int | None, user_id: int | None, period: BudgetPeriod, amount: Decimal,
             alerts: tuple[int, ...] = DEFAULT_ALERTS, today: date | None = None) -> int:
        """Vale desde el mes (o año) en curso. Lo anterior conserva el presupuesto que tenía."""
        currency, today = self._settings.get("currency"), today or date.today()
        if amount < 0 or amount != round(amount, CURRENCIES[currency]):
            raise AppError("error.amount_invalid")
        if not all(1 <= a <= 500 for a in alerts):
            raise AppError("error.setting_invalid")
        start = _start(period, today)
        with self._db.session() as s:
            if category_id and s.get(Category, category_id).kind != CategoryKind.EXPENSE:
                raise AppError("error.category_kind")
            row = None
            for old in self._same(s, category_id, user_id, period, currency):
                if old.valid_from >= start:
                    row = old
                elif old.valid_to is None or old.valid_to >= start:
                    old.valid_to = start - timedelta(days=1)
            if row is None:
                row = Budget(category_id=category_id, user_id=user_id, period=period, currency=currency, valid_from=start)
                s.add(row)
            row.amount, row.valid_to = amount, None
            current = {a.threshold: a for a in row.alerts}
            row.alerts = [current.get(t) or BudgetAlert(threshold=t) for t in sorted(set(alerts))]
            s.flush()
            return row.id

    def retire(self, budget_id: int, today: date | None = None) -> None:
        """Deja de aplicarse desde el periodo en curso."""
        with self._db.session() as s:
            row = s.get(Budget, budget_id)
            start = _start(row.period, today or date.today())
            if row.valid_from >= start:
                s.delete(row)  # no llegó a aplicarse a ningún periodo pasado
            else:
                row.valid_to = start - timedelta(days=1)

    def states(self, ledger: Ledger, year: int, month: int, parents: dict[int, int], basis: Basis = Basis.REAL) -> list[BudgetState]:
        """Los vigentes ese mes, comparados con lo gastado."""
        return self.history(ledger, [(year, month)], parents, basis)[year, month]

    def history(self, ledger: Ledger, months: Iterable[Month], parents: dict[int, int],
                basis: Basis = Basis.REAL) -> dict[Month, list[BudgetState]]:
        """Lo mismo para varios meses, leyendo una sola vez."""
        with self._db.session() as s:
            rows = list(s.scalars(select(Budget).options(selectinload(Budget.alerts)).where(Budget.currency == ledger.currency)))
        rows.sort(key=lambda b: (b.period != BudgetPeriod.MONTHLY, b.user_id or 0, b.category_id or 0))
        facts = {user: ledger.facts(Scope(user), basis) for user in {b.user_id for b in rows}}
        result = {}
        for year, month in months:
            ends = {BudgetPeriod.MONTHLY: date(year, month, monthrange(year, month)[1]), BudgetPeriod.ANNUAL: date(year, 12, 31)}
            result[year, month] = [
                BudgetState(b.id, b.category_id, b.user_id, b.period, b.amount,
                            spent(facts[b.user_id], b.period, year, month, b.category_id, parents),
                            tuple(a.threshold for a in b.alerts))
                for b in rows if b.valid_from <= ends[b.period] and (b.valid_to is None or b.valid_to >= ends[b.period])]
        return result
