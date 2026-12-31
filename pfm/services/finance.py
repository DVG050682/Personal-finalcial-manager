"""Prepara los movimientos guardados para el motor de cálculo."""
from dataclasses import dataclass, field

from sqlalchemy import select
from sqlalchemy.orm import selectinload

from ..core.currencies import CURRENCIES
from ..core.enums import AccountType, LinkStatus, Ownership
from ..db.engine import Database
from ..db.models import (Account, Category, ExchangeRate, Merchant, ScheduledPayment, Transaction, Transfer, User)
from ..finance.periods import month_of
from ..finance.totals import Basis, Fact, Movement, Scope, facts
from .categories import category_name
from .rates import Converter
from .settings import SettingsService


@dataclass
class Ledger:
    """Movimientos listos para sumar, en la moneda principal."""
    currency: str
    movements: list[Movement] = field(default_factory=list)
    unconverted: dict[str, int] = field(default_factory=dict)  # {moneda sin cambio: movimientos que no se cuentan}

    @property
    def places(self) -> int:
        return CURRENCIES[self.currency]

    def facts(self, scope: Scope = Scope(), basis: Basis = Basis.REAL) -> list[Fact]:
        return facts(self.movements, scope, basis, self.places)


@dataclass
class Snapshot:
    """Todo lo que necesita un informe, leído de una vez para que sea coherente."""
    ledger: Ledger
    names: dict[int, str]  # categorías, en el idioma pedido
    parents: dict[int, int]
    merchants: dict[int, str]
    users: dict[int, str]
    recurring: set[int]  # movimientos de gastos recurrentes

    @property
    def active(self) -> set[tuple[int, int]]:
        """Meses con algún movimiento real."""
        return {month_of(m.day) for m in self.ledger.movements}

    @property
    def years(self) -> list[int]:
        return sorted({y for y, _ in self.active}, reverse=True)

    def full_name(self, category_id: int | None) -> str | None:
        """«Alimentación / Supermercado»."""
        if category_id is None:
            return None
        parent = self.parents.get(category_id)
        return f"{self.names[parent]} / {self.names[category_id]}" if parent else self.names[category_id]


class FinanceService:
    def __init__(self, db: Database, settings: SettingsService):
        self._db, self._settings = db, settings

    def ledger(self) -> Ledger:
        with self._db.session() as s:
            currency = self._settings.get("currency")
            result, convert = Ledger(currency), Converter(currency, list(s.scalars(select(ExchangeRate))))
            accounts = {a.id: a for a in s.scalars(select(Account).options(selectinload(Account.holders)))}
            everyone = [u.id for u in s.scalars(select(User).where(User.active).order_by(User.id))]
            linked = {n for t in s.scalars(select(Transfer).where(Transfer.status == LinkStatus.CONFIRMED))
                      for n in (t.out_transaction_id, t.in_transaction_id)}
            rows = s.scalars(select(Transaction).where(Transaction.voided_at.is_(None))
                             .options(selectinload(Transaction.shares)).order_by(Transaction.operation_date, Transaction.id))
            for t in rows:
                amount = convert(t.amount, t.currency, t.operation_date)
                if amount is None:
                    result.unconverted[t.currency] = result.unconverted.get(t.currency, 0) + 1
                    continue
                account = accounts[t.account_id]
                result.movements.append(Movement(
                    t.id, t.operation_date, amount, t.type, t.account_id, t.category_id, t.merchant_id, t.ownership,
                    self._shares(t, account, everyone), (t.accrual_start, t.accrual_end) if t.accrual_start else None,
                    account.type in (AccountType.SAVINGS, AccountType.INVESTMENT), t.id in linked))
        return result

    def snapshot(self, language: str) -> Snapshot:
        ledger = self.ledger()
        with self._db.session() as s:
            categories = s.scalars(select(Category).options(selectinload(Category.translations))).all()
            return Snapshot(
                ledger, {c.id: category_name(c, language) for c in categories},
                {c.id: c.parent_id for c in categories if c.parent_id},
                dict(s.execute(select(Merchant.id, Merchant.name)).all()), dict(s.execute(select(User.id, User.name)).all()),
                set(s.scalars(select(ScheduledPayment.transaction_id).where(ScheduledPayment.recurring_id.is_not(None),
                                                                            ScheduledPayment.transaction_id.is_not(None)))))

    @staticmethod
    def _shares(t: Transaction, account: Account, everyone: list[int]) -> tuple:
        """Lo conjunto se reparte a partes iguales entre los titulares o, si solo hay uno, entre toda la familia."""
        if t.ownership == Ownership.INDIVIDUAL:
            return ((t.user_id, 1),)
        if t.ownership == Ownership.SHARED and t.shares:
            return tuple((x.user_id, x.percent) for x in sorted(t.shares, key=lambda x: x.user_id))
        people = [h.id for h in account.holders] if len(account.holders) > 1 else everyone
        return tuple((user, 1) for user in people)
