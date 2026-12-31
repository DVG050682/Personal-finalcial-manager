"""Revisión de una importación antes de guardarla."""
from PySide6.QtCore import QItemSelectionModel, Qt, QTimer, Signal
from PySide6.QtWidgets import (QAbstractItemView, QComboBox, QHBoxLayout, QLineEdit, QMenu, QMessageBox,
                               QPushButton, QTableView, QVBoxLayout, QWidget)

from ..core.enums import StagedDecision, TransactionType
from ..db.models import ImportBatch, Transaction
from ..i18n import language, tr
from ..services.app import App
from .common import attempt, busy, button, format_amount, format_date, label, read_amount, read_date
from .review_model import COLUMNS, Names, ReviewModel, has_status
from .statement_dialog import owners

_STATUSES = ("pending", "new", "confirmed", "possible", "problems", "unclassified")
_FILTERS = ("file", "bank", "account", "type", "category")
_WIDTHS = {"date": 90, "concept": 260, "amount": 95, "currency": 65, "account": 120, "type": 125, "category": 130, "classification": 105,
           "duplicate": 135, "decision": 95, "file": 130}


class ReviewPanel(QWidget):
    finished = Signal()
    confirmed = Signal()

    def __init__(self, app: App):
        super().__init__()
        self.app = app
        self.batch: ImportBatch | None = None
        self.rows = []
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(label(tr("review.title"), "title"))
        self.summary, self.warning = label("", "help"), label("", "warning")
        layout.addWidget(self.summary)
        layout.addWidget(self.warning)

        filters = QHBoxLayout()
        self.search = QLineEdit()
        self.search.setPlaceholderText(tr("review.search"))
        self.search.textChanged.connect(self.show_rows)
        filters.addWidget(self.search, 2)
        self.status = QComboBox()
        self.status.addItem(f"{tr('review.status')}: {tr('review.all')}", "")
        for status in _STATUSES:
            self.status.addItem(tr(f"review_status.{status}"), status)
        self.filters = {name: QComboBox() for name in _FILTERS}
        for combo in (self.status, *self.filters.values()):
            combo.setMinimumHeight(32)
            combo.setMinimumContentsLength(8)
            combo.activated.connect(self.show_rows)
            filters.addWidget(combo, 1)
        layout.addLayout(filters)

        actions = QHBoxLayout()
        self.actions = [button(tr("review.import"), lambda: self.decide(StagedDecision.IMPORT)),
                        button(tr("review.skip"), lambda: self.decide(StagedDecision.SKIP)),
                        button(tr("review.update"), lambda: self.decide(StagedDecision.UPDATE_EXISTING))]
        self.menus = {name: QMenu(self) for name in ("set_type", "set_category", "set_account")}
        for name, menu in self.menus.items():
            opener = QPushButton(tr(f"review.{name}"))
            opener.setMenu(menu)
            self.actions.append(opener)
        for widget in self.actions:
            actions.addWidget(widget)
        actions.addStretch()
        layout.addLayout(actions)

        self.model = ReviewModel(self.on_edit)
        self.table = QTableView()
        self.table.setModel(self.model)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setShowGrid(False)
        self.table.setWordWrap(False)
        self.table.verticalHeader().hide()
        self.table.verticalHeader().setDefaultSectionSize(30)
        for index, name in enumerate(COLUMNS):
            self.table.setColumnWidth(index, _WIDTHS[name])
        self.table.horizontalHeader().setDefaultAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        self.table.selectionModel().selectionChanged.connect(lambda *_: self.on_selection())
        layout.addWidget(self.table, 1)
        self.detail = label("", "help")
        self.detail.setMinimumHeight(38)
        layout.addWidget(self.detail)

        footer = QHBoxLayout()
        self.pending = label("")
        self.confirm = button(tr("review.confirm"), self.on_confirm, primary=True)
        footer.addWidget(self.pending, 1)
        footer.addWidget(button(tr("review.cancel"), self.on_cancel))
        footer.addWidget(self.confirm)
        layout.addLayout(footer)

    # --- carga ---------------------------------------------------------------------------
    def load(self, batch: ImportBatch) -> None:
        self.batch = batch
        people, tree = self.app.people, self.app.categories.tree(language())
        accounts = people.accounts()
        self.names = Names(
            {a.id: a.name for a in accounts}, {a.id: a.bank.name for a in accounts if a.bank},
            {c.id: c.name for c in people.cards()},
            {n.id: n.name for parent in tree for n in (parent, *parent.children)},
            {f.id: f.original_name for f in batch.files})
        self._fill_menus(tree)
        self.warning.setText("\n".join(self._warnings()))
        self.warning.setVisible(bool(self.warning.text()))
        self.reload()

    def _fill_menus(self, tree) -> None:
        for menu in self.menus.values():
            menu.clear()
        imports = self.app.imports
        for type_ in TransactionType:
            self._action(self.menus["set_type"], tr(f"transaction_type.{type_}"),
                         lambda ids, t=type_: imports.set_type(ids, t))
        for category in (c for c in tree if c.active):
            submenu = self.menus["set_category"].addMenu(category.name)
            for node in (category, *(c for c in category.children if c.active)):
                self._action(submenu, node.name, lambda ids, n=node.id: imports.set_category(ids, n))
        self._action(self.menus["set_category"], tr("review.no_category"), lambda ids: imports.set_category(ids, None))
        for text, account, card in owners(self.app):
            self._action(self.menus["set_account"], text, lambda ids, a=account, c=card: imports.set_account(ids, a, c))

    def _action(self, menu: QMenu, text: str, change) -> None:
        menu.addAction(text.replace("&", "&&")).triggered.connect(lambda: self.change(lambda: change(self.selected())))

    def _warnings(self) -> list[str]:
        lines = []
        for file in self.batch.files:
            notes, name = file.warnings or {}, file.original_name
            if breaks := notes.get("balance_breaks"):
                lines.append(tr("review.breaks", file=name, rows=", ".join(breaks[:5]) + ("…" if breaks[5:] else "")))
            if count := notes.get("ignored_count"):
                sample = " / ".join(t[:60] for t in notes["ignored"][:2])
                lines.append(tr("review.ignored", file=name, count=count, sample=sample))
            if sheets := notes.get("other_sheets"):
                lines.append(tr("review.sheets", file=name, names=", ".join(sheets)))
        for name, key, params in (self.batch.summary or {}).get("errors", ()):
            lines.append(f"{name}: {tr(key, **params)}")
        return lines[:8] + (["…"] if lines[8:] else [])

    def reload(self) -> None:
        selected = set(self.selected())
        self.rows = self.app.imports.rows(self.batch.id)
        self.model.names = self.names
        for name, combo in self.filters.items():
            current = combo.currentText() if combo.currentIndex() > 0 else None
            combo.clear()
            combo.addItem(f"{tr(f'review.{name}')}: {tr('review.all')}")
            combo.addItems(sorted({self.model.text(r, name) for r in self.rows} - {""}))
            combo.setCurrentIndex(max(0, combo.findText(current)) if current else 0)
        self.show_rows()
        self._select(selected)
        counts = self.app.imports.summary(self.batch.id)
        self.summary.setText(tr("review.summary", **counts))
        self.pending.setText(tr("review.pending", count=counts["pending"]) if counts["pending"] else tr("review.ready"))
        self.confirm.setEnabled(not counts["pending"])

    def show_rows(self) -> None:
        wanted = {n: c.currentText() for n, c in self.filters.items() if c.currentIndex() > 0}
        status, text = self.status.currentData(), self.search.text().casefold().strip()
        self.model.load([r for r in self.rows if has_status(r, status) and text in (r.concept or "").casefold()
                         and all(self.model.text(r, n) == v for n, v in wanted.items())], self.names)
        self.on_selection()

    # --- selección -----------------------------------------------------------------------
    def selected(self) -> list[int]:
        return [self.model.rows[i.row()].id for i in self.table.selectionModel().selectedRows()]

    def _select(self, ids: set[int]) -> None:
        flags = QItemSelectionModel.SelectionFlag.Select | QItemSelectionModel.SelectionFlag.Rows
        for number, row in enumerate(self.model.rows if ids else ()):
            if row.id in ids:
                self.table.selectionModel().select(self.model.index(number, 0), flags)

    def on_selection(self) -> None:
        indexes = self.table.selectionModel().selectedRows()
        for widget in self.actions:
            widget.setEnabled(bool(indexes))
        self.detail.setText(self._detail(self.model.rows[indexes[0].row()]) if len(indexes) == 1 else "")

    def _detail(self, row) -> str:
        parts = [tr("review.origin", file=self.names.files[row.import_file_id], row=row.source_locator)]
        parts += [tr(f"problem.{p}").capitalize() + "." for p in row.problems or ()]
        other = self.app.imports.counterpart(row)
        if other:
            concept = other.original_concept if isinstance(other, Transaction) else other.concept
            parts.append("\n" + tr("review.matches", day=format_date(other.operation_date), concept=concept,
                                   amount=format_amount(other.amount)))
        return " ".join(parts)

    # --- cambios -------------------------------------------------------------------------
    def change(self, action) -> None:
        def run():
            with busy():
                action()
                self.reload()
        attempt(self, run)

    def decide(self, decision: StagedDecision) -> None:
        self.change(lambda: self.app.imports.decide(self.selected(), decision))

    def on_edit(self, row_id: int, field: str, text: str) -> None:
        def action():
            read = {"operation_date": read_date, "amount": read_amount, "currency": lambda t: t.strip().upper()}
            self.app.imports.edit(row_id, field, read.get(field, str)(text))
        # Después de que la tabla cierre su editor: recargarla antes lo destruiría en uso.
        QTimer.singleShot(0, lambda: self.change(action))

    def on_confirm(self) -> None:
        counts = self.app.imports.summary(self.batch.id)
        question = tr("review.confirm_question", to_import=counts["to_import"])
        if QMessageBox.question(self, tr("review.title"), question) != QMessageBox.StandardButton.Yes:
            return

        def run():
            with busy():
                self.app.imports.confirm(self.batch.id)
        if attempt(self, run):
            QMessageBox.information(self, tr("review.title"), tr("import.done", count=counts["to_import"]))
            self.finished.emit()
            self.confirmed.emit()

    def on_cancel(self) -> None:
        answer = QMessageBox.question(self, tr("review.title"), tr("review.cancel_question"),
                                      defaultButton=QMessageBox.StandardButton.No)
        if answer == QMessageBox.StandardButton.Yes and attempt(self, lambda: self.app.imports.cancel(self.batch.id)):
            self.finished.emit()
