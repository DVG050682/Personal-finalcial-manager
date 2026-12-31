import ast
import re
from pathlib import Path

import pytest

from pfm.core import enums
from pfm.db.seed import LANGUAGES as SEEDED
from pfm.finance.totals import Basis
from pfm.importing.layout import FIELDS
from pfm.importing.values import DATE_ORDERS
from pfm.services.calendar import PaymentState
from pfm.i18n import LANGUAGES, set_language, texts, tr

ROOT = Path(__file__).parent.parent
SOURCES = [ROOT / "main.py", *(ROOT / "pfm").rglob("*.py")]


@pytest.mark.parametrize("language", ["en", "zh"])
def test_same_keys_and_placeholders(language):
    spanish, other = texts("es"), texts(language)
    assert spanish.keys() == other.keys() and all(other.values())
    for key, text in spanish.items():
        assert set(re.findall(r"\{\w+\}", text)) == set(re.findall(r"\{\w+\}", other[key])), key


def test_every_key_used_exists():
    """Cualquier texto del código con forma de clave («grupo.nombre») debe existir."""
    groups = {k.split(".")[0] for k in texts("es")}
    used = {n.value for f in SOURCES for n in ast.walk(ast.parse(f.read_text("utf-8")))
            if isinstance(n, ast.Constant) and isinstance(n.value, str)
            and re.fullmatch(r"[a-z_]+\.[a-z_0-9]+", n.value) and n.value.split(".")[0] in groups}
    # Fuera columnas («accounts.id»), nombres de archivo y principios de clave («home.step_»).
    used = {u for u in used if not u.endswith((".id", ".log", ".lock", "_"))}
    assert len(used) > 60 and used <= texts("es").keys(), used - texts("es").keys()


def test_enums_are_translated():
    keys = texts("es").keys()
    for group, enum in (("account_type", enums.AccountType), ("card_type", enums.CardType),
                        ("transaction_type", enums.TransactionType), ("duplicate", enums.DuplicateStatus),
                        ("decision", enums.StagedDecision), ("classification", enums.ClassificationStatus),
                        ("batch_status", enums.BatchStatus), ("category_kind", enums.CategoryKind),
                        ("rule_match", enums.RuleMatch), ("ownership", enums.Ownership), ("link_status", enums.LinkStatus),
                        ("link_kind", enums.LinkKind), ("frequency", enums.FrequencyUnit), ("basis", Basis),
                        ("budget_period", enums.BudgetPeriod), ("payment_state", PaymentState), ("rule_origin", enums.RuleOrigin), ("import_mode", enums.ImportMode), ("field", FIELDS),
                        ("date_order", DATE_ORDERS), ("backup_reason", ("auto", "manual", "migration", "restore", "import"))):
        assert {f"{group}.{v}" for v in enum} <= keys


def test_languages():
    assert tuple(LANGUAGES) == SEEDED
    try:
        set_language("zh")
        assert tr("common.save") == "保存"
        set_language("fr")
        assert tr("error.name_taken", name="{x}") == "Ya existe «{x}»."
    finally:
        set_language("es")


def test_layers():
    """Los datos y la lógica no dependen de la interfaz."""
    for folder in ("core", "db", "services", "importing", "classification", "finance", "reports", "drive", "i18n"):
        for file in (ROOT / "pfm" / folder).rglob("*.py"):
            assert not re.search(r"PySide6|\bui\b", file.read_text("utf-8")), file
