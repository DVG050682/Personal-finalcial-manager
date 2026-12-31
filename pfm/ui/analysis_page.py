from PySide6.QtWidgets import QHBoxLayout, QTabWidget, QVBoxLayout, QWidget

from ..finance.totals import Basis, Flow, Scope, totals
from ..i18n import language, tr
from ..services.app import App
from .analysis_tabs import CompareTab, MerchantsTab, SummaryTab, View, YearsTab, reload_combo
from .common import busy, format_amount, label
from .forms import combo


def scope_options(app: App) -> list[tuple[str, Scope]]:
    people = app.people.users()
    return [(tr("analysis.family"), Scope())] + ([(u.name, Scope(u.id)) for u in people] +
                                                [(tr("analysis.joint"), Scope(joint=True))] if len(people) > 1 else [])


class AnalysisPage(QWidget):
    def __init__(self, app: App):
        super().__init__()
        self.app, self.data = app, None
        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 24, 28, 24)
        layout.setSpacing(10)
        row = QHBoxLayout()
        row.addWidget(label(tr("nav.analysis"), "title"))
        row.addStretch()
        self.scope, self.basis = combo([]), combo([(tr(f"basis.{b}"), b) for b in Basis])
        for box in (self.scope, self.basis):
            box.setMinimumWidth(180)
            box.activated.connect(lambda _: self.show_data())
            row.addWidget(box)
        layout.addLayout(row)
        self.tabs = QTabWidget()
        self.summary, self.compare, self.years, self.merchants = SummaryTab(), CompareTab(), YearsTab(app), MerchantsTab()
        for name, tab in (("summary", self.summary), ("compare", self.compare), ("years", self.years),
                          ("merchants", self.merchants)):
            self.tabs.addTab(tab, tr(f"analysis.tab_{name}"))
        self.tabs.currentChanged.connect(lambda _: self.show_data())
        layout.addWidget(self.tabs, 1)
        self.notes = label("", "help")
        layout.addWidget(self.notes)

    def refresh(self) -> None:
        with busy():
            self.data = self.app.finance.snapshot(language())
        reload_combo(self.scope, scope_options(self.app))
        self.show_data()

    def show_data(self) -> None:
        if self.data is None:
            return
        facts = self.data.ledger.facts(self.scope.currentData(), Basis(self.basis.currentData()))
        years = sorted({f.month[0] for f in facts} | set(self.data.years), reverse=True)
        self.tabs.currentWidget().load(View(self.data, facts, years))
        self.notes.setText("\n".join(self._warnings(facts)))

    def _warnings(self, facts) -> list[str]:
        ledger, lines = self.data.ledger, []
        if not ledger.movements and not ledger.unconverted:
            return [tr("analysis.no_data")]
        pending = [f for f in facts if f.category_id is None and f.flow in (Flow.EXPENSE, Flow.INCOME)]
        if pending:
            lines.append(tr("analysis.warn_unclassified", count=len({f.movement_id for f in pending}),
                            amount=format_amount(totals(pending).expense)))
        if proposed := len(self.app.links.list()):
            lines.append(tr("analysis.warn_links", count=proposed))
        lines += [tr("analysis.warn_rates", currency=c, count=n) for c, n in ledger.unconverted.items()]
        if any(f.flow == Flow.CASH for f in facts):
            lines.append(tr("analysis.warn_cash"))
        return lines
