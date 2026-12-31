"""Las vistas de «Análisis». Todas parten de los mismos hechos, ya filtrados por persona y tipo de gasto."""
from collections import Counter
from dataclasses import dataclass
from decimal import Decimal

from PySide6.QtCore import QLocale, Qt
from PySide6.QtWidgets import QCheckBox, QHBoxLayout, QHeaderView, QLabel, QTableWidget, QVBoxLayout, QWidget

from ..finance.analysis import ALL_MONTHS, Usage, compare, equivalent_months, statistics, usage
from ..finance.totals import Fact, Flow, Totals, by_month, group, totals
from ..i18n import tr
from ..services.finance import Snapshot
from .common import fill, format_amount, label, table
from .forms import category_options, combo


def month_name(month: int, short: bool = False) -> str:
    form = QLocale.FormatType.ShortFormat if short else QLocale.FormatType.LongFormat
    return QLocale().standaloneMonthName(month, form).capitalize()


def percent(value: Decimal | None, sign: bool = False) -> str:
    if value is None:
        return "—"
    text = format_amount(round(value, 1)).rstrip("0").rstrip(",.")
    return f"{'+' if sign and value > 0 else ''}{text} %"


def money(value: Decimal) -> str:
    """Las medias tienen infinitos decimales: aquí sí se redondea, solo para enseñarlas."""
    return format_amount(round(value, 2))


def align_numbers(widget: QTableWidget, first: int = 1) -> None:
    right = Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
    for column in range(first, widget.columnCount()):
        widget.horizontalHeaderItem(column).setTextAlignment(right)
        for row in range(widget.rowCount()):
            widget.item(row, column).setTextAlignment(right)


def compact(widget: QTableWidget, *columns: int) -> QTableWidget:
    """Esas columnas (o todas) ocupan lo que ocupe su texto."""
    for column in columns or range(widget.columnCount()):
        widget.horizontalHeader().setSectionResizeMode(column, QHeaderView.ResizeMode.ResizeToContents)
    return widget


def reload_combo(box, options: list[tuple[str, object]], default: int = 0) -> None:
    current = box.currentText()
    box.clear()
    for text, value in options:
        box.addItem(text, value)
    index = box.findText(current) if current else -1
    box.setCurrentIndex(index if index >= 0 else min(default, len(options) - 1))


@dataclass
class View:
    """Lo que recibe cada pestaña."""
    data: Snapshot
    facts: list[Fact]
    years: list[int]  # también los futuros a los que llega el gasto normalizado


class _Tab(QWidget):
    def __init__(self):
        super().__init__()
        self.view: View | None = None
        self.box = QVBoxLayout(self)
        self.box.setContentsMargins(0, 12, 0, 0)
        self.box.setSpacing(10)
        self.bar = QHBoxLayout()
        self.box.addLayout(self.bar)

    def choice(self, options=()) -> object:
        widget = combo(list(options))
        widget.setMinimumWidth(110)
        widget.activated.connect(lambda _: self.show_data())
        self.bar.addWidget(widget)
        return widget

    def load(self, view: View) -> None:
        self.view = view
        self.fill_choices()
        self.show_data()

    def fill_choices(self) -> None:
        reload_combo(self.year, [(str(y), y) for y in self.view.years])

    def show_data(self) -> None:
        raise NotImplementedError


class SummaryTab(_Tab):
    def __init__(self):
        super().__init__()
        self.year = self.choice()
        self.stats = label("", "help")
        self.bar.addWidget(self.stats, 1)
        self.months = table([tr(f"analysis.{n}") for n in ("month", "income", "expense", "balance", "rate", "saved", "cash")])
        compact(self.months, 0, 4)
        self.categories = table([tr("review.category"), tr("analysis.expense"), tr("analysis.percent")])
        compact(self.categories, 1, 2)
        tables = QHBoxLayout()
        tables.addWidget(self.months, 3)
        tables.addWidget(self.categories, 2)
        self.box.addLayout(tables, 1)

    def show_data(self) -> None:
        year, data = self.year.currentData(), self.view.data
        facts = [f for f in self.view.facts if f.month[0] == year]
        months = by_month(facts)
        rows = [self._row(month_name(m), months.get((year, m), Totals())) for m in ALL_MONTHS] if year else []
        fill(self.months, rows + ([self._row(tr("analysis.total"), totals(facts))] if rows else []))
        align_numbers(self.months)
        spent = group(facts, lambda f: f.category_id)
        total = sum(spent.values())
        fill(self.categories, [[data.full_name(c) or tr("classification.pending"), format_amount(v),
                                percent(v / total * 100 if total else None)] for c, v in sorted(spent.items(), key=lambda x: -x[1])])
        align_numbers(self.categories)
        s = statistics(self.view.facts, data.active, year) if year else None
        self.stats.setText("" if not s or not s.highest else tr(
            "analysis.stats", months=s.months, expense=money(s.average_expense), income=money(s.average_income),
            high=month_name(s.highest[0]).lower(), high_amount=format_amount(s.highest[1]),
            low=month_name(s.lowest[0]).lower(), low_amount=format_amount(s.lowest[1])))

    @staticmethod
    def _row(name: str, t: Totals) -> list[str]:
        return [name, *(format_amount(v) for v in (t.income, t.expense, t.balance)), percent(t.rate),
                format_amount(t.saved), format_amount(t.cash)]


class CompareTab(_Tab):
    VIEWS = ("totals", "months", "categories", "subcategories", "merchants")

    def __init__(self):
        super().__init__()
        self.now = self.choice()
        self.bar.addWidget(QLabel(tr("analysis.with")))
        self.before = self.choice()
        self.kind = self.choice([(tr(f"view.{v}"), v) for v in self.VIEWS])
        self.equivalent = QCheckBox(tr("analysis.equivalent"))
        self.equivalent.setChecked(True)
        self.equivalent.toggled.connect(lambda _: self.show_data())
        self.bar.addWidget(self.equivalent)
        self.bar.addStretch()
        self.warning = label("", "warning")
        self.box.addWidget(self.warning)
        self.table = table(["", "", "", tr("analysis.change"), tr("analysis.percent")])
        self.box.addWidget(self.table, 1)
        self.note = label("", "help")
        self.box.addWidget(self.note)

    def fill_choices(self) -> None:
        years = [(str(y), y) for y in self.view.data.years]
        reload_combo(self.now, years)
        reload_combo(self.before, years, 1)

    def show_data(self) -> None:
        data, before, now = self.view.data, self.before.currentData(), self.now.currentData()
        self.warning.hide()
        fill(self.table, [])
        self.note.clear()
        if before is None or before == now:
            self.note.setText(tr("analysis.need_two"))
            return
        months = equivalent_months(data.active, before, now) if self.equivalent.isChecked() else ALL_MONTHS
        if not months:
            self.note.setText(tr("analysis.no_common"))
            return
        result = compare(self.view.facts, data.active, before, now, data.parents, months, data.recurring)
        if result.partial:
            self.warning.setText("\n".join(tr("analysis.partial", year=y, months=self._names(m))
                                           for y, m in result.missing.items() if m))
            self.warning.show()
        kind = self.kind.currentData()
        unknown = tr("classification.pending")
        lines, name = {
            "totals": (result.totals, lambda k: tr(f"line.{k}")), "months": (result.by_month, month_name),
            "categories": (result.by_category, lambda k: data.names.get(k, unknown)),
            "subcategories": (result.by_subcategory, lambda k: data.full_name(k) or unknown),
            "merchants": (result.by_merchant, lambda k: data.merchants[k])}[kind]
        self.table.setHorizontalHeaderLabels([self.kind.currentText(), str(before), str(now), tr("analysis.change"),
                                              tr("analysis.percent")])
        fill(self.table, [[name(x.key), format_amount(x.before), format_amount(x.now),
                           ("+" if x.change > 0 else "") + format_amount(x.change), percent(x.percent, True)] for x in lines])
        align_numbers(self.table)
        self.note.setText(tr("analysis.compared", months=self._names(result.months)))

    @staticmethod
    def _names(months) -> str:
        return ", ".join(month_name(m).lower() for m in months)


class YearsTab(_Tab):
    """«¿Cuánto he gastado en gasolina cada año?»"""

    def __init__(self, app):
        super().__init__()
        self.app = app
        self.category = self.choice()
        self.category.setMaxVisibleItems(20)
        self.bar.addStretch()
        self.table = years_table()
        self.box.addWidget(self.table, 1)
        self.box.addWidget(label(tr("analysis.average_note"), "help"))

    def fill_choices(self) -> None:
        reload_combo(self.category, category_options(self.app, "expense"))

    def show_data(self) -> None:
        chosen, data = self.category.currentData(), self.view.data
        facts = [f for f in self.view.facts if chosen in (f.category_id, data.parents.get(f.category_id))]
        fill(self.table, year_rows(data, usage(facts, lambda _: chosen), chosen, self.view.years))
        align_numbers(self.table)


def years_table() -> QTableWidget:
    return compact(table([tr("analysis.year"), tr("analysis.total"), tr("analysis.percent"), tr("analysis.monthly_average"),
                          tr("analysis.purchases"), *(month_name(m, short=True) for m in ALL_MONTHS)]))


def same_months(data: Snapshot, before: Usage | None, year: int) -> Decimal | None:
    """Lo del año anterior en los meses que ya tienen datos este año: comparar seis meses con doce engañaría."""
    months = [m for y, m in data.active if y == year] or ALL_MONTHS
    return None if before is None else sum((before.months.get(m, Decimal(0)) for m in months), Decimal(0))


def growth(now: Decimal, before: Decimal | None) -> str:
    return percent((now - before) / before * 100 if before is not None and before > 0 else None, True)


def year_rows(data: Snapshot, found: dict, key, years: list[int]) -> list[list[str]]:
    """Un año por fila: total, variación, media, compras y meses."""
    rows = []
    for year in years:
        if (use := found.get((key, year))) is None:
            continue
        change = growth(use.total, same_months(data, found.get((key, year - 1)), year))
        active = len({m for y, m in data.active if y == year}) or len(use.months)
        rows.append([str(year), format_amount(use.total), change, money(use.total / active), str(use.count),
                     *(format_amount(use.months[m]) if m in use.months else "" for m in ALL_MONTHS)])
    return rows


class MerchantsTab(_Tab):
    def __init__(self):
        super().__init__()
        self.year, self.keys = self.choice(), []
        self.bar.addStretch()
        self.table = table([tr("classify.merchant").split(" (")[0].split("（")[0], tr("review.category"), tr("analysis.total"),
                            tr("analysis.monthly_average"), tr("analysis.purchases"), tr("analysis.ticket"),
                            tr("analysis.previous"), tr("analysis.percent")])
        compact(self.table, 1, 6)
        self.table.itemSelectionChanged.connect(self.show_detail)
        self.box.addWidget(self.table, 3)
        self.title = label("", "subtitle")
        self.box.addWidget(self.title)
        self.detail = years_table()
        self.box.addWidget(self.detail, 1)

    def show_data(self) -> None:
        year, data = self.year.currentData(), self.view.data
        self.found = usage(self.view.facts, lambda f: f.merchant_id)
        categories: dict = {}
        for f in self.view.facts:
            if f.flow == Flow.EXPENSE and f.month[0] == year:
                categories.setdefault(f.merchant_id, Counter())[f.category_id] += 1
        items = sorted(((k, u) for (k, y), u in self.found.items() if y == year), key=lambda x: -x[1].total)
        self.keys = [k for k, _ in items]
        active = len({m for y, m in data.active if y == year}) or 1
        rows = []
        for key, use in items:
            before = same_months(data, self.found.get((key, year - 1)), year)
            rows.append([data.merchants.get(key, tr("analysis.no_merchant")),
                         data.full_name(categories[key].most_common(1)[0][0]) or tr("classification.pending"),
                         format_amount(use.total), money(use.total / active), str(use.count), money(use.average),
                         format_amount(before), growth(use.total, before)])
        fill(self.table, rows)
        align_numbers(self.table, 2)
        self.show_detail()

    def show_detail(self) -> None:
        rows = self.table.selectionModel().selectedRows()
        key = self.keys[rows[0].row()] if rows else self.keys[0] if self.keys else None
        self.title.setText(self.view.data.merchants.get(key, tr("analysis.no_merchant")) if self.keys else "")
        fill(self.detail, year_rows(self.view.data, self.found, key, self.view.years))
        align_numbers(self.detail)
