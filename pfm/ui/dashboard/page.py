"""Panel: lee los datos una vez y los reparte. Cambiar un filtro no vuelve a leer la base."""
from datetime import date
from decimal import Decimal

from PySide6.QtWidgets import QFrame, QGridLayout, QHBoxLayout, QScrollArea, QVBoxLayout, QWidget

from ...core.enums import BudgetPeriod
from ...finance.analysis import ALL_MONTHS
from ...finance.budgets import BudgetState
from ...finance.periods import Month
from ...finance.totals import Basis, Fact, Flow, Scope, Totals, by_month, group
from ...i18n import language, tr
from ...services.app import App
from ...services.calendar import state
from ..analysis_page import scope_options
from ..analysis_tabs import align_numbers, month_name, percent, reload_combo
from ..budgets_page import LEVELS, alert_text, level
from ..common import busy, fill, format_amount, format_date, label, table
from ..forms import category_options, combo
from .cards import Card, ChartCard, Tile
from .charts import BEFORE, EXPENSE, INCOME, SAVINGS, Bar, BarList, MonthChart, Series

TOP = 8
TILES = ("expense", "income", "balance", "normalized")


def change(now: Decimal, before: Decimal) -> str | None:
    return percent((now - before) / before * 100, sign=True) if before > 0 else None


def inside(month: int) -> str:
    """El mes dentro de una frase: en español va en minúscula."""
    return month_name(month).lower() if language() == "es" else month_name(month)


def month_year(month: int, year: int) -> str:
    return tr("dashboard.month_group", month=inside(month), year=year)


class DashboardPage(QWidget):
    def __init__(self, app: App):
        super().__init__()
        self.app, self.data = app, None
        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 24, 28, 12)
        layout.setSpacing(10)
        layout.addWidget(label(tr("nav.dashboard"), "title"))
        self.filters, row = QWidget(), QHBoxLayout()
        self.filters.setLayout(row)
        row.setContentsMargins(0, 0, 0, 0)
        self.month = combo([(month_name(m), m) for m in ALL_MONTHS])
        self.year, self.scope, self.category = combo([]), combo([]), combo([])
        self.basis = combo([(tr(f"basis.{b}"), b) for b in Basis])
        self.period = combo([(tr("dashboard.period_month"), "month"), (tr("dashboard.period_year"), "year")])
        for box in (self.month, self.year, self.scope, self.category, self.basis, self.period):
            box.setMinimumWidth(80)
            box.activated.connect(lambda _: self.show_data())
            row.addWidget(box, 1)
        layout.addWidget(self.filters)
        self.none = label(tr("analysis.no_data"), "help")
        layout.addWidget(self.none)
        self.scroll, body = QScrollArea(), QWidget()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll.setWidget(body)
        layout.addWidget(self.scroll, 1)
        self._build(body)

    def _build(self, body: QWidget) -> None:
        body.setObjectName("board")
        column = QVBoxLayout(body)
        column.setContentsMargins(0, 0, 8, 12)
        column.setSpacing(10)
        self.tiles, self.groups = {}, {}
        for name in ("month", "year"):
            self.groups[name] = label("", "subtitle")
            column.addWidget(self.groups[name])
            row = QHBoxLayout()
            for figure in TILES:
                self.tiles[name, figure] = Tile(tr(f"dashboard.{figure}"))
                row.addWidget(self.tiles[name, figure], 1)
            column.addLayout(row)
        column.addWidget(label(tr("dashboard.click"), "help"))
        self.flow = ChartCard(tr("dashboard.flow"), MonthChart(), ["", ""])
        self.savings = ChartCard(tr("dashboard.savings"), MonthChart(), ["", ""])
        self.categories = ChartCard("", BarList(), ["", ""])
        self.merchants = ChartCard("", BarList(), ["", ""])
        self.years = ChartCard(tr("dashboard.years"), MonthChart(lines=True), ["", ""])
        self.budgets = ChartCard(tr("dashboard.budgets"), BarList(), ["", ""])
        self.budgets.empty.setText(tr("budgets.none"))
        self.payment_table = table([tr("calendar.due"), tr("field.concept"), tr("field.amount"), tr("common.status")])
        self.payments = Card(tr("dashboard.payments"), self.payment_table, tr("dashboard.no_payments"))
        self.family = ChartCard(tr("dashboard.family"), BarList(), ["", ""])
        self.family.box.insertWidget(1, label(tr("dashboard.family_help"), "help"))
        for card in (self.flow, self.savings, self.years):
            card.chart.clicked.connect(self.pick_month)
        self.categories.chart.clicked.connect(self.pick_category)
        grid = QGridLayout()
        grid.setSpacing(10)
        for n, card in enumerate((self.flow, self.savings, self.categories, self.merchants, self.years, self.budgets,
                                  self.payments, self.family)):
            grid.addWidget(card, n // 2, n % 2)
        grid.setColumnStretch(0, 1)
        grid.setColumnStretch(1, 1)
        column.addLayout(grid)
        self.notes = label("", "help")
        column.addWidget(self.notes)
        column.addStretch()

    # --- filtros -------------------------------------------------------------------------
    def refresh(self) -> None:
        first = self.data is None or not self.data.active
        with busy():
            self.data = self.app.finance.snapshot(language())
        has_data = bool(self.data.active)
        for widget in (self.filters, self.scroll):
            widget.setVisible(has_data)
        self.none.setVisible(not has_data)
        if not has_data:
            return
        reload_combo(self.year, [(str(y), y) for y in self.data.years])
        reload_combo(self.scope, scope_options(self.app))
        reload_combo(self.category, [(tr("dashboard.all_categories"), None), *category_options(self.app, "expense")])
        if first:  # se abre por lo último que hay, no por el mes en curso, que suele estar vacío
            self.month.setCurrentIndex(max(self.data.active)[1] - 1)
        self.show_data()

    def pick_month(self, index: int) -> None:
        self.month.setCurrentIndex(index)
        self.show_data()

    def pick_category(self, category_id: int) -> None:
        self.category.setCurrentIndex(self.category.findData(category_id))
        self.show_data()

    # --- datos ---------------------------------------------------------------------------
    def show_data(self) -> None:
        year, month, scope = self.year.currentData(), self.month.currentData(), self.scope.currentData()
        basis, ledger = Basis(self.basis.currentData()), self.data.ledger
        real, normal = ledger.facts(scope), ledger.facts(scope, Basis.NORMALIZED)
        facts = real if basis == Basis.REAL else normal
        self._show_tiles(year, month, by_month(real), by_month(normal))
        chosen = self.category.currentData()
        spending = [f for f in facts if f.flow == Flow.EXPENSE and self._inside(f, chosen)]
        self._show_months(year, month, facts, spending, chosen)
        whole_year = self.period.currentData() == "year"
        when = str(year) if whole_year else month_year(month, year)
        now = [f for f in spending if f.month[0] == year and (whole_year or f.month[1] == month)]
        self._show_breakdown(now, chosen, when)
        self._show_budgets(year, month, scope, basis)
        self._show_payments()
        self._show_family(scope, basis, year, None if whole_year else month, chosen, when)
        self.notes.setText("\n".join(tr("analysis.warn_rates", currency=c, count=n) for c, n in ledger.unconverted.items()))

    def _inside(self, f: Fact, category_id: int | None) -> bool:
        return category_id is None or category_id in (f.category_id, self.data.parents.get(f.category_id))

    def _show_tiles(self, year: int, month: int, real: dict[Month, Totals], normal: dict[Month, Totals]) -> None:
        active, empty = self.data.active, Totals()
        self.groups["month"].setText(month_year(month, year).capitalize())
        self.groups["year"].setText(tr("dashboard.year_group", year=year))
        now, before = real.get((year, month), empty), real.get((year - 1, month), empty)
        known = (year, month) in active
        both = [m for m in ALL_MONTHS if {(year, m), (year - 1, m)} <= active]

        def tile(group_name: str, name: str, value: Decimal, note: str = "", shown: bool = True) -> None:
            self.tiles[group_name, name].show_value(format_amount(value) if shown else "—",
                                                    note if shown else tr("dashboard.no_month"))

        def versus(name: str) -> str:
            text = change(getattr(now, name), getattr(before, name)) if (year - 1, month) in active else None
            return tr("dashboard.vs_month", change=text, month=inside(month), year=year - 1) if text else tr("dashboard.no_previous")

        def versus_year(name: str) -> str:
            a, b = (sum((getattr(real.get((y, m), empty), name) for m in both), Decimal(0)) for y in (year, year - 1))
            text = change(a, b)
            return tr("dashboard.vs_year", change=text, year=year - 1) if text else tr("dashboard.no_previous")

        whole = totals_of(real, year)
        for name in ("expense", "income"):
            tile("month", name, getattr(now, name), versus(name), known)
            tile("year", name, getattr(whole, name), versus_year(name))
        for group_name, t, shown in (("month", now, known), ("year", whole, True)):
            tile(group_name, "balance", t.balance, "" if t.rate is None else tr("dashboard.rate", rate=percent(t.rate)), shown)
        spread = normal.get((year, month), empty).expense
        tile("month", "normalized", spread, tr("dashboard.normalized_help"), known or bool(spread))
        tile("year", "normalized", totals_of(normal, year).expense, tr("dashboard.normalized_help"))

    def _show_months(self, year: int, month: int, facts: list[Fact], spending: list[Fact], chosen: int | None) -> None:
        active, empty = self.data.active, Totals()
        every, spent = by_month(facts), by_month(spending)

        def values(found: dict[Month, Totals], y: int, name: str) -> list[Decimal | None]:
            """Un mes sin movimientos queda en blanco; con movimientos pero sin gasto, a cero."""
            return [getattr(found.get((y, m), empty), name) if (y, m) in active or (y, m) in found else None for m in ALL_MONTHS]
        short, full = ([month_name(m, short) for m in ALL_MONTHS] for short in (True, False))
        name = self._suffix(chosen)
        series = [Series(tr("dashboard.expense"), EXPENSE, values(spent, year, "expense"))]
        if chosen is None:
            series.insert(0, Series(tr("dashboard.income"), INCOME, values(every, year, "income")))
        self.flow.title.setText(f"{tr('dashboard.flow' if chosen is None else 'dashboard.spending')}, {year}{name}")
        self.flow.load_months(short, full, series, month - 1)
        self.savings.title.setText(f"{tr('dashboard.savings')}, {year}")
        self.savings.load_months(short, full, [Series(tr("dashboard.balance"), SAVINGS, values(every, year, "balance"))], month - 1)
        lines = [Series(str(y), color, values(spent, y, "expense")) for y, color in ((year - 1, BEFORE), (year, EXPENSE))]
        self.years.title.setText(tr("dashboard.years") + name)
        self.years.load_months(short, full, lines, month - 1)

    def _suffix(self, category_id: int | None) -> str:
        return "" if category_id is None else f" · {self.data.names[category_id]}"

    def _show_breakdown(self, now: list[Fact], chosen: int | None, when: str) -> None:
        """Sin filtro, por categoría; con una elegida, por sus subcategorías."""
        data, amount = self.data, tr("field.amount")
        if chosen is None:
            found = group(now, lambda f: data.parents.get(f.category_id, f.category_id))
        else:
            found = group(now, lambda f: f.category_id)
        names = {k: data.names[k] if k else tr("classification.pending") for k in found}
        self.categories.title.setText(f"{tr('dashboard.categories')}, {when}{self._suffix(chosen)}")
        self.categories.load_bars(top_bars(found, names, clickable=True), [tr("report.category"), amount])
        shops = group(now, lambda f: f.merchant_id)
        names = {k: data.merchants[k] if k else tr("analysis.no_merchant") for k in shops}
        self.merchants.title.setText(f"{tr('dashboard.merchants')}, {when}{self._suffix(chosen)}")
        self.merchants.load_bars(top_bars(shops, names), [tr("report.merchant"), amount])

    def _show_budgets(self, year: int, month: int, scope: Scope, basis: Basis) -> None:
        states = self.app.budgets.states(self.data.ledger, year, month, self.data.parents, basis)
        if scope.user_id:
            states = [b for b in states if b.user_id == scope.user_id]
        self.budgets.title.setText(f"{tr('dashboard.budgets')}, {month_year(month, year)}")
        self.budgets.load_bars([self._budget_bar(b) for b in states], [tr("budgets.what"), tr("budgets.used")], Decimal(100))

    def _budget_bar(self, b: BudgetState) -> Bar:
        name = self.data.full_name(b.category_id) or tr("budgets.everything")
        extra = [self.data.users[b.user_id]] if b.user_id else []
        if b.period == BudgetPeriod.ANNUAL:
            extra.append(tr("budget_period.annual"))
        text = tr("dashboard.budget_text", spent=format_amount(b.spent), amount=format_amount(b.amount), used=percent(b.used))
        alert = f" · {alert_text(b)}" if b.remaining < 0 else ""
        return Bar(name + (f" ({', '.join(extra)})" if extra else ""), max(b.used, Decimal(0)), text + alert, LEVELS[level(b)])

    def _show_payments(self) -> None:
        today = date.today()
        payments = self.app.calendar.list(90)[:TOP]
        fill(self.payment_table, [[format_date(p.due_date), p.concept, f"{format_amount(p.expected_amount)} {p.currency}",
                                   tr(f"payment_state.{state(p, today)}")] for p in payments])
        align_numbers(self.payment_table, 2)
        self.payment_table.setFixedHeight(40 + 36 * len(payments))
        self.payments.set_empty(not payments)

    def _show_family(self, scope: Scope, basis: Basis, year: int, month: int | None, chosen: int | None, when: str) -> None:
        people = self.app.people.users()
        self.family.setVisible(len(people) > 1 and scope == Scope())
        if self.family.isHidden():
            return
        found = {u.id: sum((f.amount for f in self.data.ledger.facts(Scope(u.id), basis)
                            if f.flow == Flow.EXPENSE and f.month[0] == year and month in (None, f.month[1])
                            and self._inside(f, chosen)), Decimal(0)) for u in people}
        self.family.title.setText(f"{tr('dashboard.family')}, {when}{self._suffix(chosen)}")
        # Siempre en el mismo orden: no es una clasificación.
        self.family.load_bars([Bar(u.name, found[u.id], format_amount(found[u.id])) for u in people] if any(found.values()) else [],
                              [tr("report.people"), tr("field.amount")])


def totals_of(months: dict[Month, Totals], year: int) -> Totals:
    result = Totals()
    for (y, _), t in months.items():
        if y == year:
            for name in Flow:
                setattr(result, name, getattr(result, name) + getattr(t, name))
    return result


def top_bars(found: dict[int | None, Decimal], names: dict[int | None, str], clickable: bool = False) -> list[Bar]:
    """Las mayores y, sumadas, las demás. Lo que queda en negativo (más devuelto que gastado) solo cuenta en el resto."""
    order = sorted(found.items(), key=lambda x: (-x[1], names[x[0]]))
    shown = [(k, v) for k, v in order if v > 0][:TOP]
    rest = sum((v for _, v in order), Decimal(0)) - sum((v for _, v in shown), Decimal(0))
    bars = [Bar(names[k], v, format_amount(v), key=k if clickable else None) for k, v in shown]
    return bars + ([Bar(tr("report.other"), rest, format_amount(rest), BEFORE)] if rest else [])
