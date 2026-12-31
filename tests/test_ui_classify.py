"""Bandeja, preguntas, categorías, reglas y ajustes de la IA, en la ventana."""
import time

from PySide6.QtWidgets import QApplication, QDialog, QLabel, QLineEdit
from sqlalchemy import select
from test_classification import Fake, add, category, codes
from test_ui import go, shown, window  # noqa: F401

from pfm.core.enums import AIStatus
from pfm.db.models import Transaction
from pfm.i18n import tr
from pfm.ui.category_dialogs import CategoryDialog, MerchantDialog, RuleDialog
from pfm.ui.classify_dialog import LATER, UNKNOWN, CategoryPicker, ClassifyDialog


def answer(monkeypatch, *results):
    """Responde a cada pregunta: un código de categoría, o el resultado del diálogo. Guarda lo que se vio."""
    results, seen = list(results), []

    def run(dialog):
        seen.append(" ".join(w.text() for kind in (QLabel, QLineEdit) for w in dialog.findChildren(kind)))
        result = results.pop(0)
        if isinstance(result, str):
            dialog.category.setCurrentIndex(dialog.category.findData(category(dialog.app, result)))
            return 1
        return result
    monkeypatch.setattr(QDialog, "exec", run)
    return seen


def test_tray(window, app, account_id, monkeypatch):  # noqa: F811
    add(app, account_id, "COSA A", "COSA A 2", "COSA B", "COSA C", amount="-98.76")
    window.pages["home"].refresh()
    assert window.pages["home"].figures["unclassified"].text() == "4"
    page = go(window, "classify")
    seen = answer(monkeypatch, "other.gifts", UNKNOWN, LATER)
    page.on_ask()
    assert codes(app) == [("other.gifts", "user")] * 2 + [(None, "unknown"), (None, "pending")]
    assert "COSA A" in seen[0] and "98" not in " ".join(seen)
    page.table.selectAll()
    answer(monkeypatch, "leisure.sports")
    page.on_together()
    assert page.items == [] and page.count.text() == tr("classify.empty")


def test_dialog_needs_a_category(window, app, account_id, shown):  # noqa: F811
    add(app, account_id, "COSA A")
    dialog = ClassifyDialog(window, app, app.classification.pending())
    assert dialog.category.currentIndex() == -1
    dialog.buttons.itemAt(dialog.buttons.count() - 1).widget().click()
    assert shown == [tr("error.category_required")] and not dialog.result()


def test_change_category_of_movements(window, app, account_id, monkeypatch, shown):  # noqa: F811
    add(app, account_id, "MERCADONA", "COSA")
    add(app, account_id, "NOMINA", amount="9", type="income")
    page = go(window, "movements")
    page.table.selectAll()
    page.on_category()
    assert shown == [tr("classify.same_kind")]
    page.table.clearSelection()
    page.table.selectRow(1)
    answer(monkeypatch, "other.gifts")
    page.on_category()
    assert codes(app)[1] == ("other.gifts", "user")
    assert CategoryPicker(window, app, "income", ["X"]).category.findData(category(app, "food")) == -1


def test_categories_rules_and_merchants(window, app, account_id):  # noqa: F811
    page = go(window, "categories")
    dialog = CategoryDialog(page, app, parent_id=category(app, "food"))
    dialog.names["es"].setText("Vinos")
    dialog.save()
    page.refresh()
    node = next(n for p in app.categories.tree("es") for n in p.children if n.name == "Vinos")
    edit = CategoryDialog(page, app, node)
    edit.names["en"].setText("Wine")
    edit.save()
    assert app.categories.names(node.id) == {"es": "Vinos", "en": "Wine"}

    rule = RuleDialog(page, app)
    rule.pattern.setText("bodega")
    rule.category.setCurrentIndex(rule.category.findData(node.id))
    rule.save()
    page.tabs.setCurrentIndex(1)
    assert page.rules.table.item(0, 1).text() == "BODEGA"
    page.rules.table.selectRow(0)
    RuleDialog(page, app, page.rules.current()).save()
    page.rules.on_toggle()
    assert not app.classification.rules()[0].active

    page.tabs.setCurrentIndex(2)
    page.merchants.search.setText("amazon prime")
    assert page.merchants.table.rowCount() == 1
    page.merchants.table.selectRow(0)
    merchant = MerchantDialog(page, app, page.merchants.current())
    merchant.aliases.appendPlainText("AMZ PRIME")
    merchant.save()
    add(app, account_id, "AMZ PRIME 3")
    assert codes(app) == [("leisure.subscriptions", "rule")]


def test_ai_from_the_window(window, app, account_id, shown, vault, monkeypatch):  # noqa: F811
    add(app, account_id, "KROXAN")
    page = go(window, "classify")
    page.on_ai()
    assert shown == [tr("classify.ai_off")]

    settings = go(window, "settings")
    settings.ai_enabled.setChecked(True)
    settings.on_save()
    assert shown[-1] == tr("error.ai_key") and not app.settings.get("ai_enabled")
    settings.ai_key.setText("clave-secreta")
    settings.on_save()
    assert app.classification.ai_enabled() and vault == {"anthropic_api_key": "clave-secreta"}
    assert settings.ai_key.text() == "" and b"clave-secreta" not in app.paths.database.read_bytes()

    fake = Fake({"KROXAN": (AIStatus.IDENTIFIED, "leisure.sports", "Kroxan", 95, "")})
    monkeypatch.setattr("pfm.classification.ai.AnthropicClassifier", lambda key, model: fake)
    page = go(window, "classify")
    page.on_ai()
    assert "KROXAN" in shown[-1]
    limit = time.monotonic() + 10
    while window.ai.running and time.monotonic() < limit:
        QApplication.processEvents()
    assert codes(app) == [("leisure.sports", "ai")] and page.message.text() == tr("classify.ai_done", count=1)
    with app.db.session() as s:
        assert s.scalars(select(Transaction.merchant_id)).one()
    settings = go(window, "settings")
    settings.on_delete_key()
    assert vault == {} and not app.classification.ai_enabled()
