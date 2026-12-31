from PySide6.QtWidgets import QAbstractItemView, QHBoxLayout, QVBoxLayout, QWidget

from ..core.enums import LinkStatus
from ..db.models import Transaction
from ..i18n import tr
from ..services.app import App
from .common import attempt, busy, button, fill, format_amount, format_date, label, table
from .forms import combo


class LinksPage(QWidget):
    """Traspasos, pagos de tarjeta y reembolsos: lo que se ha emparejado y lo que falta por decidir."""

    def __init__(self, app: App):
        super().__init__()
        self.app, self.items = app, []
        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 24, 28, 24)
        layout.setSpacing(12)
        layout.addWidget(label(tr("nav.links"), "title"))
        layout.addWidget(label(tr("links.help"), "help"))
        row = QHBoxLayout()
        self.status = combo([(tr(f"link_status.{s}"), s) for s in LinkStatus])
        self.status.setMinimumWidth(170)
        self.status.activated.connect(lambda _: self.refresh())
        self.confirm = button(tr("links.confirm"), lambda: self.change(self.app.links.confirm), primary=True)
        self.reject = button(tr("links.reject"), lambda: self.change(self.app.links.reject))
        for widget in (self.status, self.confirm, self.reject, button(tr("links.detect"), self.on_detect)):
            row.addWidget(widget)
        row.addStretch()
        layout.addLayout(row)
        self.table = table([tr("links.kind"), tr("links.out"), tr("links.into"), tr("field.amount")])
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.table.itemSelectionChanged.connect(self.update_buttons)
        layout.addWidget(self.table, 1)
        self.message = label("", "help")
        layout.addWidget(self.message)

    def refresh(self) -> None:
        accounts = {a.id: a.name for a in self.app.people.accounts()}
        cards = {c.id: c.name for c in self.app.people.cards()}

        def side(t: Transaction | None) -> str:
            if t is None:
                return tr("links.no_counterpart")
            return f"{format_date(t.operation_date)} · {cards.get(t.card_id) or accounts[t.account_id]} · {t.original_concept}"
        self.items = self.app.links.list(self.status.currentData())
        fill(self.table, [[tr(f"link_kind.{link.kind}"), side(out), side(into),
                           f"{format_amount(into.amount if into else -out.amount)} {out.currency}"] for link, out, into in self.items])
        self.message.clear()
        self.update_buttons()

    def update_buttons(self) -> None:
        chosen, status = bool(self.table.selectionModel().selectedRows()), self.status.currentData()
        self.confirm.setEnabled(chosen and status != LinkStatus.CONFIRMED)
        self.reject.setEnabled(chosen and status != LinkStatus.REJECTED)

    def change(self, action) -> None:
        ids = [self.items[i.row()][0].id for i in self.table.selectionModel().selectedRows()]
        attempt(self, lambda: action(ids))
        self.refresh()

    def on_detect(self) -> None:
        def run():
            with busy():
                counts = self.app.links.detect()
                self.refresh()
            self.message.setText(tr("links.found", **counts))
        attempt(self, run)
