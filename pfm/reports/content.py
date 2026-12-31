"""Hojas de un informe en un idioma. Aquí solo se elige qué texto va con cada dato; los cálculos vienen hechos."""
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from enum import Enum

from ..core.enums import OUTSIDE_SPENDING, Ownership, TransactionType
from ..db.models import Transaction
from ..finance.analysis import ALL_MONTHS, statistics, usage
from ..finance.periods import Month
from ..finance.totals import Fact, Flow, Totals, by_month, group, totals
from ..services.calendar import state
from .data import ReportData

type Cell = str | int | Decimal | date | None


class Kind(Enum):
    TEXT = "text"
    WIDE = "wide"
    DATE = "date"
    MONEY = "money"
    PERCENT = "percent"
    NUMBER = "number"


@dataclass
class Table:
    columns: list[tuple[str, Kind]]
    rows: list[list[Cell]]
    total: bool = False  # la última fila es el total
    title: str = ""


@dataclass
class Sheet:
    name: str
    title: str
    tables: list[Table]
    notes: list[str] = field(default_factory=list)


@dataclass
class Dashboard:
    """Las tablas en las que se apoyan los gráficos, además de los indicadores."""
    name: str
    title: str
    notes: list[str]
    indicators: list[tuple[str, Kind, Cell]]
    months: Table
    categories: Table
    merchants: Table
    years: Table | None
    budgets: Table | None


@dataclass
class Report:
    language: str
    dashboard: Dashboard
    sheets: list[Sheet]


def fraction(value: Decimal | None) -> Decimal | None:
    """Los porcentajes van a Excel como fracción: 15 % es 0,15."""
    return None if value is None else (value / 100).quantize(Decimal("0.0001"))


def _change(now: Decimal, before: Decimal) -> Decimal | None:
    return fraction((now - before) / before * 100) if before > 0 else None


class Builder:
    TOP = 8

    def __init__(self, data: ReportData, language: str, tr: Callable[..., str]):
        self.data, self.language, self.tr = data, language, tr
        self.names = data.names[language]
        self.parents, self.currency = data.snapshot.parents, data.snapshot.ledger.currency
        self.years = data.snapshot.years
        self.accounts = {a.id: a.name for a in data.accounts}
        self.users = {u.id: u.name for u in data.users}
        self.money = tr("report.amount_in", currency=self.currency)

    def build(self) -> Report:
        by_type = lambda *types: [t for t in self.data.transactions if t.type in types]
        sheets = [self._monthly(), self._annual(), self._categories(), self._merchants(),
                  self._list("expenses", by_type(TransactionType.EXPENSE, TransactionType.REFUND), -1),
                  self._list("incomes", by_type(TransactionType.INCOME), 1),
                  self._internal(by_type(*OUTSIDE_SPENDING)), self._budgets(), self._recurring(), self._calendar(), self._settings()]
        sheets += [self._movements(y, [t for t in self.data.transactions if t.operation_date.year == y])
                   for y in sorted({t.operation_date.year for t in self.data.transactions})]
        return Report(self.language, self._dashboard(), sheets)

    # --- textos --------------------------------------------------------------------------
    def month(self, number: int) -> str:
        return self.tr(f"month.{number}")

    def day(self, day: date) -> str:
        return day.strftime("%Y-%m-%d" if self.language == "zh" else "%d/%m/%Y")

    def category(self, category_id: int | None) -> tuple[str, str]:
        """(categoría, subcategoría)."""
        if category_id is None:
            return self.tr("classification.pending"), ""
        parent = self.parents.get(category_id)
        return (self.names[parent], self.names[category_id]) if parent else (self.names[category_id], "")

    def merchant(self, merchant_id: int | None) -> str:
        return self.data.snapshot.merchants.get(merchant_id, "")

    def people(self, t: Transaction) -> str:
        if t.ownership == Ownership.SHARED and t.shares:
            return ", ".join(f"{self.users[s.user_id]} {s.percent.normalize():f} %" for s in sorted(t.shares, key=lambda s: s.user_id))
        return self.users[t.user_id] if t.ownership == Ownership.INDIVIDUAL else self.tr("ownership.joint").split(",")[0].split("，")[0]

    def _sheet(self, name: str, *tables: Table, notes=()) -> Sheet:
        title = self.tr(f"sheet.{name}")
        return Sheet(title, title, list(tables), list(notes))

    # --- hojas ---------------------------------------------------------------------------
    def _dashboard(self) -> Dashboard:
        tr, data = self.tr, self.data
        year, month = data.last_month or (data.today.year, data.today.month)
        real, normal = ([f for f in facts if f.month[0] == year] for facts in (data.real, data.normalized))
        whole, months, spread = totals(real), by_month(real), by_month(normal)
        pending = {f.movement_id for f in data.real if f.category_id is None and f.flow in (Flow.EXPENSE, Flow.INCOME)}
        last = months.get((year, month), Totals())
        indicators = [
            ("report.period", Kind.NUMBER, str(year)), ("report.last_month", Kind.TEXT, self.month(month)),
            ("report.month_expense", Kind.MONEY, last.expense),
            ("report.month_normalized", Kind.MONEY, spread.get((year, month), Totals()).expense),
            ("report.year_expense", Kind.MONEY, whole.expense), ("report.year_income", Kind.MONEY, whole.income),
            ("report.year_balance", Kind.MONEY, whole.balance), ("report.year_rate", Kind.PERCENT, fraction(whole.rate)),
            ("report.unclassified", Kind.NUMBER, len(pending)), ("report.links", Kind.NUMBER, data.proposed)]

        def value(found: dict[Month, Totals], y: int, m: int, name: str = "expense") -> Decimal | None:
            """Un mes sin datos queda en blanco: un cero diría que no se gastó nada."""
            return getattr(found[y, m], name) if (y, m) in found else None
        rows = [[self.month(m), value(months, year, m, "income"), value(months, year, m), value(spread, year, m),
                 value(months, year, m, "balance")] for m in ALL_MONTHS]
        money = Kind.MONEY
        years = None
        if len(self.years) > 1:
            before = by_month(f for f in data.real if f.month[0] == year - 1)
            years = Table([(tr("analysis.month"), Kind.TEXT), (str(year - 1), money), (str(year), money)],
                          [[self.month(m), value(before, year - 1, m), value(months, year, m)] for m in ALL_MONTHS], title=tr("report.chart_years"))
        states = [b for b in data.budgets.get((year, month), ()) if b.period == "monthly" and b.user_id is None]
        budgets = Table([(tr("budgets.what"), Kind.TEXT), (tr("budgets.amount"), money), (tr("budgets.spent"), money)],
                        [[self._limit(b.category_id), b.amount, b.spent] for b in states[:self.TOP]],
                        title=tr("report.chart_budgets")) if states else None
        return Dashboard(
            tr("sheet.dashboard"), tr("report.title"), [self._updated(), tr("report.readonly")],
            [(tr(key), kind, value) for key, kind, value in indicators],
            Table([(tr("analysis.month"), Kind.TEXT), (tr("analysis.income"), money), (tr("report.expense"), money),
                   (tr("report.normalized"), money), (tr("analysis.balance"), money)], rows, title=f"{tr('report.chart_months')}, {year}"),
            self._top("report.category", real, lambda f: self.parents.get(f.category_id, f.category_id),
                      lambda k: self.category(k)[0], "report.chart_categories", year),
            self._top("report.merchant", [f for f in real if f.merchant_id], lambda f: f.merchant_id, self.merchant,
                      "report.chart_merchants", year), years, budgets)

    def _updated(self) -> str:
        return self.tr("report.updated", when=f"{self.day(self.data.when.date())} {self.data.when:%H:%M}", currency=self.currency)

    def _top(self, head: str, facts: list[Fact], key, name, title: str, year: int) -> Table:
        """Los mayores y, juntos, los demás: el total de la tabla es el de verdad."""
        found = sorted(((k, v) for k, v in group(facts, key).items() if v > 0), key=lambda x: (-x[1], x[0] or 0))
        rows = [[name(k), v] for k, v in found[:self.TOP]]
        if rest := sum((v for _, v in found[self.TOP:]), Decimal(0)):
            rows.append([self.tr("report.other"), rest])
        return Table([(self.tr(head), Kind.TEXT), (self.money, Kind.MONEY)], rows, title=f"{self.tr(title)}, {year}")

    def _monthly(self) -> Sheet:
        tr, real, normal = self.tr, by_month(self.data.real), by_month(self.data.normalized)
        money, empty = Kind.MONEY, Totals()
        rows = []
        for year, month in sorted(real.keys() | normal.keys(), reverse=True):
            t = real.get((year, month), empty)
            rows.append([year, self.month(month), t.income, t.expense, normal.get((year, month), empty).expense, t.balance,
                         fraction(t.rate), t.saved, t.cash])
        return self._sheet("monthly", Table(
            [(tr("analysis.year"), Kind.NUMBER), (tr("analysis.month"), Kind.TEXT), (tr("analysis.income"), money),
             (tr("report.expense"), money), (tr("report.normalized"), money), (tr("analysis.balance"), money),
             (tr("analysis.rate"), Kind.PERCENT), (tr("analysis.saved"), money), (tr("analysis.cash"), money)], rows))

    def _annual(self) -> Sheet:
        tr, data, money, rows = self.tr, self.data, Kind.MONEY, []
        monthly = by_month(data.real)
        spread = group(data.normalized, lambda f: f.month[0])
        for year in self.years:
            s = statistics(data.real, data.snapshot.active, year)
            before = sum((monthly[year - 1, m].expense for y, m in data.snapshot.active if y == year and (year - 1, m) in monthly), Decimal(0))
            rows.append([year, s.months, s.totals.income, s.totals.expense, spread.get(year, Decimal(0)), s.totals.balance,
                         fraction(s.totals.rate), round(s.average_expense, 2), s.totals.saved, _change(s.totals.expense, before)])
        return self._sheet("annual", Table(
            [(tr("analysis.year"), Kind.NUMBER), (tr("report.months_with_data"), Kind.NUMBER), (tr("analysis.income"), money),
             (tr("report.expense"), money), (tr("report.normalized"), money), (tr("analysis.balance"), money),
             (tr("analysis.rate"), Kind.PERCENT), (tr("analysis.monthly_average"), money), (tr("analysis.saved"), money),
             (tr("report.vs_previous"), Kind.PERCENT)], rows))

    def _by_year(self, found: dict, head: list[tuple[str, Kind]], name) -> Table:
        """Una columna por año y otra con el total."""
        rows = [[*name(k), *(v.get(y, Decimal(0)) for y in self.years), sum(v.values(), Decimal(0))] for k, v in found.items()]
        columns = [*head, *((str(y), Kind.MONEY) for y in self.years), (self.tr("analysis.total"), Kind.MONEY)]
        if rows:
            size = len(self.years) + 1
            sums = [sum((r[len(head) + n] for r in rows), Decimal(0)) for n in range(size)]
            rows.append([self.tr("analysis.total"), *[None] * (len(head) - 1), *sums])
        return Table(columns, rows, total=bool(rows))

    def _categories(self) -> Sheet:
        """Agrupadas por categoría, y dentro por subcategoría."""
        found = self.data.spent_by_year(lambda f: f.category_id)
        order = list(self.data.spent_by_year(lambda f: self.parents.get(f.category_id, f.category_id)))
        found = dict(sorted(found.items(), key=lambda x: order.index(self.parents.get(x[0], x[0]))))
        table = self._by_year(found, [(self.tr("report.category"), Kind.TEXT), (self.tr("report.subcategory"), Kind.TEXT)],
                              self.category)
        year = self.years[0] if self.years else self.data.today.year
        uses = usage([f for f in self.data.real if f.month[0] == year], lambda f: f.category_id)
        months = Table([(self.tr("report.category"), Kind.TEXT), (self.tr("report.subcategory"), Kind.TEXT),
                        *((self.month(m), Kind.MONEY) for m in ALL_MONTHS)],
                       [[*self.category(k), *(uses[k, year].months.get(m) for m in ALL_MONTHS)] for k in found if (k, year) in uses],
                       title=str(year))
        return self._sheet("categories", table, months)

    def _merchants(self) -> Sheet:
        found = self.data.spent_by_year(lambda f: f.merchant_id)
        counts: dict = {}
        for (k, _), use in usage(self.data.real, lambda f: f.merchant_id).items():
            counts[k] = counts.get(k, 0) + use.count
        head = [(self.tr("report.merchant"), Kind.TEXT), (self.tr("analysis.purchases"), Kind.NUMBER)]
        table = self._by_year(found, head, lambda k: (self.merchant(k) or self.tr("analysis.no_merchant"), counts[k]))
        if table.total:
            table.rows[-1][1] = sum(counts.values())
        return self._sheet("merchants", table)

    def _list(self, name: str, items: list[Transaction], sign: int) -> Sheet:
        rows = []
        for t in items:
            amount = self.data.amounts.get(t.id)
            rows.append([t.operation_date, t.original_concept, self.merchant(t.merchant_id), *self.category(t.category_id),
                         None if amount is None else amount * sign, self.accounts[t.account_id], self._card(t), self.people(t)])
        tr = self.tr
        return self._sheet(name, Table(
            [(tr("field.date"), Kind.DATE), (tr("field.concept"), Kind.WIDE), (tr("report.merchant"), Kind.TEXT),
             (tr("report.category"), Kind.TEXT), (tr("report.subcategory"), Kind.TEXT), (self.money, Kind.MONEY),
             (tr("review.account"), Kind.TEXT), (tr("report.card"), Kind.TEXT), (tr("report.people"), Kind.TEXT)], rows))

    def _card(self, t: Transaction) -> str:
        return self.data.cards[t.card_id].name if t.card_id else ""

    def _internal(self, items: list[Transaction]) -> Sheet:
        tr, by_id, other = self.tr, {t.id: t for t in self.data.transactions}, {}
        for link in self.data.links:
            other[link.out_transaction_id], other[link.in_transaction_id] = link.in_transaction_id, link.out_transaction_id

        def linked(t: Transaction) -> str:
            pair = by_id.get(other.get(t.id))
            return f"{self.day(pair.operation_date)} · {self.accounts[pair.account_id]} · {pair.original_concept}" if pair else ""
        return self._sheet("internal", Table(
            [(tr("field.date"), Kind.DATE), (tr("common.type"), Kind.TEXT), (tr("field.concept"), Kind.WIDE), (tr("field.amount"), Kind.MONEY),
             (tr("common.currency"), Kind.TEXT), (tr("review.account"), Kind.TEXT), (tr("report.card"), Kind.TEXT),
             (tr("report.linked_with"), Kind.WIDE)],
            [[t.operation_date, tr(f"transaction_type.{t.type}"), t.original_concept, t.amount, t.currency,
              self.accounts[t.account_id], self._card(t), linked(t)] for t in items]))

    def _limit(self, category_id: int | None) -> str:
        return self.tr("budgets.everything") if category_id is None else " / ".join(filter(None, self.category(category_id)))

    def _budgets(self) -> Sheet:
        tr, rows, seen = self.tr, [], set()
        for (year, month), states in sorted(self.data.budgets.items(), reverse=True):
            for b in states:
                annual = b.period == "annual"
                if annual and (b.budget_id, year) in seen:
                    continue
                seen.add((b.budget_id, year))
                rows.append([year, "" if annual else self.month(month), self._limit(b.category_id),
                             self.users.get(b.user_id, tr("analysis.family")), tr(f"budget_period.{b.period}"), b.amount, b.spent,
                             b.remaining, fraction(b.used),
                             tr("budgets.over") if b.remaining < 0 else tr("budgets.reached", n=b.alert) if b.alert else ""])
        money = Kind.MONEY
        return self._sheet("budgets", Table(
            [(tr("analysis.year"), Kind.NUMBER), (tr("analysis.month"), Kind.TEXT), (tr("budgets.what"), Kind.TEXT),
             (tr("analysis.scope"), Kind.TEXT), (tr("common.type"), Kind.TEXT), (tr("budgets.amount"), money),
             (tr("budgets.spent"), money), (tr("budgets.remaining"), money), (tr("budgets.used"), Kind.PERCENT),
             (tr("budgets.alert"), Kind.TEXT)], rows))

    def _recurring(self) -> Sheet:
        tr = self.tr
        return self._sheet("recurring", Table(
            [(tr("field.concept"), Kind.WIDE), (tr("field.amount"), Kind.MONEY), (tr("common.currency"), Kind.TEXT),
             (tr("recurring.every"), Kind.NUMBER), (tr("recurring.frequency"), Kind.TEXT), (tr("report.category"), Kind.TEXT),
             (tr("report.subcategory"), Kind.TEXT), (tr("recurring.first"), Kind.DATE), (tr("recurring.end"), Kind.DATE),
             (tr("common.status"), Kind.TEXT)],
            [[r.concept, r.amount, r.currency, r.frequency_interval, tr(f"frequency.{r.frequency_unit}"),
              *(self.category(r.category_id) if r.category_id else ("", "")), r.first_payment_date, r.end_date,
              tr("common.active" if r.active else "common.inactive")] for r in self.data.recurring]))

    def _calendar(self) -> Sheet:
        tr = self.tr
        return self._sheet("calendar", Table(
            [(tr("calendar.due"), Kind.DATE), (tr("field.concept"), Kind.WIDE), (tr("calendar.expected"), Kind.MONEY),
             (tr("common.currency"), Kind.TEXT), (tr("report.category"), Kind.TEXT), (tr("report.subcategory"), Kind.TEXT),
             (tr("review.account"), Kind.TEXT), (tr("common.status"), Kind.TEXT)],
            [[p.due_date, p.concept, p.expected_amount, p.currency,
              *(self.category(p.category_id) if p.category_id else ("", "")), self.accounts.get(p.account_id, ""),
              tr(f"payment_state.{state(p, self.data.today)}")] for p in self.data.payments]), notes=[tr("report.note_forecast")])

    def _settings(self) -> Sheet:
        tr, data, text = self.tr, self.data, Kind.TEXT
        general = Table([(tr("report.indicator"), text), (tr("report.value"), text)],
                        [[tr("report.version"), data.version], [tr("report.main_currency"), self.currency],
                         [tr("report.people"), ", ".join(self.users.values())]])
        accounts = Table([(tr("common.name"), text), (tr("common.type"), text), (tr("common.currency"), text), (tr("accounts.holders"), text)],
                         [[a.name, tr(f"account_type.{a.type}"), a.currency, ", ".join(h.name for h in a.holders)] for a in data.accounts],
                         title=tr("report.accounts"))
        rates = Table([(tr("field.date"), Kind.DATE), (tr("common.currency"), text), (self.tr("rates.value", currency=self.currency), Kind.NUMBER)],
                      [[r.day, r.base, r.rate] for r in data.rates if r.quote == self.currency], title=tr("report.rates"))
        notes = [tr(f"report.note_{n}") for n in ("internal", "refund", "normalized", "forecast", "values")]
        notes += [tr("analysis.warn_rates", currency=c, count=n) for c, n in data.snapshot.ledger.unconverted.items()]
        return self._sheet("settings", general, accounts, *([rates] if rates.rows else []),
                           notes=[self._updated(), tr("report.readonly"), *notes])

    def _movements(self, year: int, items: list[Transaction]) -> Sheet:
        tr, text = self.tr, Kind.TEXT
        name = tr("sheet.movements", year=year)
        return Sheet(name, name, [Table(
            [(tr("field.date"), Kind.DATE), (tr("field.concept"), Kind.WIDE), (tr("field.amount"), Kind.MONEY), (tr("common.currency"), text),
             (tr("common.type"), text), (tr("report.category"), text), (tr("report.subcategory"), text), (tr("report.merchant"), text),
             (tr("review.account"), text), (tr("report.card"), text), (tr("report.people"), text), (tr("movement.from"), Kind.DATE),
             (tr("movement.to"), Kind.DATE), (tr("review.classification"), text), (tr("report.origin"), text), (tr("movement.notes"), Kind.WIDE)],
            [[t.operation_date, t.original_concept, t.amount, t.currency, tr(f"transaction_type.{t.type}"),
              *(("", "") if t.type in OUTSIDE_SPENDING else self.category(t.category_id)), self.merchant(t.merchant_id),
              self.accounts[t.account_id], self._card(t), self.people(t), t.accrual_start, t.accrual_end,
              "" if t.type in OUTSIDE_SPENDING else tr(f"classification.{t.classification_status}"), tr(f"origin.{t.origin}"),
              t.notes or ""] for t in items])])
