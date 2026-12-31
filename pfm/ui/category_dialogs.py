"""Formularios de categorías, reglas y establecimientos."""
from PySide6.QtWidgets import QLineEdit, QPlainTextEdit, QWidget

from ..core.enums import CategoryKind, RuleMatch
from ..db.models import ClassificationRule, Merchant
from ..i18n import LANGUAGES, language, tr
from ..services.app import App
from ..services.categories import CategoryNode
from .common import label
from .forms import CategoryBox, Form, combo


class CategoryDialog(Form):
    def __init__(self, parent: QWidget, app: App, node: CategoryNode | None = None, kind: str = CategoryKind.EXPENSE,
                 parent_id: int | None = None):
        super().__init__(parent, app, tr("review.category"))
        self.category_id, self.kind = node.id if node else None, None
        current = app.categories.names(node.id) if node else {}
        self.names = {}
        for code in sorted(LANGUAGES, key=lambda c: c != language()):
            self.names[code] = QLineEdit(current.get(code, ""))
            self.names[code].setMaxLength(80)
            self.form.addRow(LANGUAGES[code], self.names[code])
        self.form.addRow("", label(tr("categories.one_name"), "help"))
        if node is None:
            self.kind = combo([(tr(f"category_kind.{k}"), k) for k in CategoryKind], kind)
            self.kind.currentIndexChanged.connect(self._load_parents)
            self.parent_box = combo([])
            self.form.addRow(tr("common.type"), self.kind)
            self.form.addRow(tr("categories.parent"), self.parent_box)
            self._load_parents()
            self.parent_box.setCurrentIndex(max(0, self.parent_box.findData(parent_id)) if parent_id else 0)
        self.add_buttons()

    def _load_parents(self) -> None:
        self.parent_box.clear()
        self.parent_box.addItem(tr("common.none"), None)
        for node in self.app.categories.tree(language()):
            if node.kind == self.kind.currentData() and node.active:
                self.parent_box.addItem(node.name, node.id)

    def save(self) -> None:
        names = {code: field.text() for code, field in self.names.items()}
        extra = {"category_id": self.category_id} if self.kind is None else {
            "kind": CategoryKind(self.kind.currentData()), "parent_id": self.parent_box.currentData()}
        self.category_id = self.app.categories.save(names, **extra)


class RuleDialog(Form):
    def __init__(self, parent: QWidget, app: App, rule: ClassificationRule | None = None):
        super().__init__(parent, app, tr("categories.tab_rules"))
        self.rule_id = rule.id if rule else None
        self.match = combo([(tr(f"rule_match.{m}"), m) for m in (RuleMatch.KEYWORD, RuleMatch.EXACT, RuleMatch.MERCHANT,
                                                                 RuleMatch.REGEX)], rule.match if rule else None)
        self.pattern = QLineEdit(rule.pattern or "" if rule else "")
        self.merchant = combo([(m.name, m.id) for m in app.classification.merchants()], rule.match_merchant_id if rule else None)
        self.category = CategoryBox(app, current=rule.category_id if rule else None)
        self.account = combo([(tr("common.all"), None), *((a.name, a.id) for a in app.people.accounts())],
                             rule.account_id if rule else None)
        self.form.addRow(tr("rules.match"), self.match)
        self.form.addRow(tr("rules.pattern"), self.pattern)
        self.form.addRow(tr("classify.merchant").split(" (")[0].split("（")[0], self.merchant)
        self.form.addRow(tr("review.category"), self.category)
        self.form.addRow(tr("rules.account"), self.account)
        self.match.currentIndexChanged.connect(self._show_fields)
        self._show_fields()
        self.add_buttons()

    def _show_fields(self) -> None:
        by_merchant = self.match.currentData() == RuleMatch.MERCHANT
        self.form.setRowVisible(self.pattern, not by_merchant)
        self.form.setRowVisible(self.merchant, by_merchant)

    def save(self) -> None:
        self.app.classification.save_rule(
            match=RuleMatch(self.match.currentData()), pattern=self.pattern.text(), category_id=self.category.value(),
            account_id=self.account.currentData(), match_merchant_id=self.merchant.currentData(), rule_id=self.rule_id)


class MerchantDialog(Form):
    def __init__(self, parent: QWidget, app: App, merchant: Merchant | None = None):
        super().__init__(parent, app, tr("categories.tab_merchants"))
        self.merchant_id = merchant.id if merchant else None
        self.name = QLineEdit(merchant.name if merchant else "")
        self.name.setMaxLength(120)
        self.aliases = QPlainTextEdit("\n".join(sorted(a.normalized_concept for a in merchant.aliases)) if merchant else "")
        self.aliases.setFixedHeight(110)
        self.category = CategoryBox(app, current=merchant.default_category_id if merchant else None, optional=True)
        self.form.addRow(tr("common.name"), self.name)
        self.form.addRow(tr("merchants.aliases"), self.aliases)
        self.form.addRow("", label(tr("merchants.aliases_help"), "help"))
        self.form.addRow(tr("merchants.category"), self.category)
        self.add_buttons()

    def save(self) -> None:
        self.app.classification.save_merchant(self.name.text(), self.aliases.toPlainText().splitlines(),
                                              self.category.value(), self.merchant_id)
