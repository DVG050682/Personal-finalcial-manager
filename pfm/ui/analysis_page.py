"""Resumen por meses y categorías."""
from decimal import Decimal

from PySide6.QtCore import QLocale, Qt
from PySide6.QtWidgets import QHBoxLayout, QHeaderView, QTableWidget, QVBoxLayout, QWidget

from ..finance.totals import Basis, Flow, Scope, Totals, by_month, group, totals
from ..i18n import language, tr
from ..services.app import App
from .common import busy, fill, format_amount, label, table
from .forms import combo


def month_name(month: int, short: bool = False) -> str:
    form = QLocale.FormatType.ShortFormat if short else QLocale.FormatType.LongFormat
    return QLocale().standaloneMonthName(month, form).capitalize()


def percent(value: Decimal | None) -> str:
    return "—" if value is None else f"{format_amount(round(value, 1)).rstrip('0').rstrip(',.')} %"


def align_numbers(widget: QTableWidget, first: int = 1) -> None:
    for row in range(widget.rowCount()):
        for column in range(first, widget.columnCount()):
            widget.item(row, column).setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)


def scope_options(app: App) -> list[tuple[str, Scope]]:
    people = app.people.users()
    return [(tr("analysis.family"), Scope())] + ([(u.name, Scope(u.id)) for u in people] +
                                                [(tr("analysis.joint"), Scope(joint=True))] if len(people) > 1 else [])


class AnalysisPage(QWidget):
    def __init__(self, app: App):
        super().__init__()
        self.app, self.ledger = app, None
        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 24, 28, 24)
        layout.setSpacing(12)
        layout.addWidget(label(tr("nav.analysis"), "title"))
        row = QHBoxLayout()
        self.year, self.scope = combo([]), combo([])
        self.basis = combo([(tr(f"basis.{b}"), b) for b in Basis])
        for box in (self.year, self.scope, self.basis):
            box.setMinimumWidth(140)
            box.activated.connect(lambda _: self.show_data())
            row.addWidget(box)
        row.addStretch()
        layout.addLayout(row)
        self.months = table([tr(f"analysis.{n}") for n in ("month", "income", "expense", "balance", "rate", "saved", "cash")])
        self.months.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        self.categories = table([tr("review.category"), tr("analysis.expense"), tr("analysis.percent")])
        self.categories.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self.categories.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        tables = QHBoxLayout()
        tables.addWidget(self.months, 3)
        tables.addWidget(self.categories, 2)
        layout.addLayout(tables, 1)
        self.notes = label("", "help")
        layout.addWidget(self.notes)

    def refresh(self) -> None:
        with busy():
            self.ledger = self.app.finance.ledger()
        years = sorted({f.month[0] for f in self.ledger.facts(basis=Basis.NORMALIZED)} | {m.day.year for m in self.ledger.movements},
                       reverse=True)
        for box, options in ((self.year, [(str(y), y) for y in years]), (self.scope, scope_options(self.app))):
            current = box.currentText()
            box.clear()
            for text, value in options:
                box.addItem(text, value)
            box.setCurrentIndex(max(0, box.findText(current)) if options else -1)
        self.show_data()

    def show_data(self) -> None:
        year, scope = self.year.currentData(), self.scope.currentData()
        facts = [f for f in self.ledger.facts(scope, Basis(self.basis.currentData())) if f.month[0] == year]
        months = by_month(facts)
        rows = [self._row(month_name(m), months.get((year, m), Totals())) for m in range(1, 13)] if year else []
        fill(self.months, rows + ([self._row(tr("analysis.total"), totals(facts))] if rows else []))
        align_numbers(self.months)
        names = self._names()
        spent = group(facts, lambda f: f.category_id)
        total = sum(spent.values())
        fill(self.categories, [[names.get(c, tr("classification.pending")), format_amount(v), percent(v / total * 100) if total else "—"]
                               for c, v in sorted(spent.items(), key=lambda x: -x[1])])
        align_numbers(self.categories)
        self.notes.setText("\n".join(self._warnings(facts)) if self.ledger.movements or self.ledger.unconverted
                           else tr("analysis.no_data"))

    def _names(self) -> dict[int, str]:
        return {n.id: n.name if n is p else f"{p.name} / {n.name}" for p in self.app.categories.tree(language())
                for n in (p, *p.children)}

    @staticmethod
    def _row(name: str, t: Totals) -> list[str]:
        return [name, *(format_amount(v) for v in (t.income, t.expense, t.balance)), percent(t.rate),
                format_amount(t.saved), format_amount(t.cash)]

    def _warnings(self, facts) -> list[str]:
        lines = []
        pending = [f for f in facts if f.category_id is None and f.flow in (Flow.EXPENSE, Flow.INCOME)]
        if pending:
            lines.append(tr("analysis.warn_unclassified", count=len({f.movement_id for f in pending}),
                            amount=format_amount(totals(pending).expense)))
        if proposed := len(self.app.links.list()):
            lines.append(tr("analysis.warn_links", count=proposed))
        lines += [tr("analysis.warn_rates", currency=c, count=n) for c, n in self.ledger.unconverted.items()]
        if any(f.flow == Flow.CASH for f in facts):
            lines.append(tr("analysis.warn_cash"))
        return lines
