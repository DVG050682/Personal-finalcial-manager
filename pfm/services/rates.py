"""Tipos de cambio introducidos por el usuario. Sin uno, un importe en otra moneda no se suma: se avisa."""
from bisect import bisect_right
from datetime import date
from decimal import Decimal

from sqlalchemy import select

from ..core.currencies import CURRENCIES
from ..core.errors import AppError
from ..db.engine import Database
from ..db.models import ExchangeRate
from .settings import SettingsService


class Converter:
    def __init__(self, target: str, rates: list[ExchangeRate]):
        self.target, self._rates = target, {}
        for r in sorted(rates, key=lambda r: r.day):
            if r.quote == target:
                self._rates.setdefault(r.base, []).append((r.day, r.rate))

    def __call__(self, amount: Decimal, currency: str, day: date) -> Decimal | None:
        """Con el último cambio conocido ese día o, si es anterior a todos, con el primero."""
        if currency == self.target:
            return amount
        rates = self._rates.get(currency)
        if not rates:
            return None
        index = max(0, bisect_right([d for d, _ in rates], day) - 1)
        return round(amount * rates[index][1], CURRENCIES[self.target])


class RateService:
    def __init__(self, db: Database, settings: SettingsService):
        self._db, self._settings = db, settings

    def list(self) -> list[ExchangeRate]:
        with self._db.session() as s:
            return list(s.scalars(select(ExchangeRate).order_by(ExchangeRate.day.desc(), ExchangeRate.base)))

    def save(self, day: date, base: str, rate: Decimal) -> None:
        """1 unidad de `base` = `rate` en la moneda principal."""
        quote = self._settings.get("currency")
        if base not in CURRENCIES or base == quote:
            raise AppError("error.currency_unknown")
        if not 0 < rate < 10 ** 6 or rate != round(rate, 8):
            raise AppError("error.amount_invalid")
        with self._db.session() as s:
            s.merge(ExchangeRate(day=day, base=base, quote=quote, rate=rate))

    def delete(self, day: date, base: str, quote: str) -> None:
        with self._db.session() as s:
            s.delete(s.get(ExchangeRate, (day, base, quote)))
