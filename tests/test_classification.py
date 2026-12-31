"""Reglas, aprendizaje, anonimización e IA (simulada: no se llama a ningún servicio)."""
import json
from types import SimpleNamespace

import anthropic
import httpx2
import pytest
from conftest import movement
from sqlalchemy import select
from test_importing import HEADER
from test_imports import bank, fails  # noqa: F401

from pfm.classification import ai
from pfm.classification.concepts import anonymize, can_learn, concept_key
from pfm.classification.rules import contains
from pfm.core.enums import AIStatus, CategoryKind, RuleMatch
from pfm.core.errors import AppError
from pfm.db.models import AIClassificationCache, Transaction
from pfm.importing.values import normalize


def code(app, category_id):
    return next((n.code for p in app.categories.tree("es") for n in (p, *p.children) if n.id == category_id), None)


def category(app, wanted):
    return next(n.id for p in app.categories.tree("es") for n in (p, *p.children) if n.code == wanted)


def add(app, account_id, *concepts, amount="-5", **extra):
    with app.db.session() as s:
        s.add_all(movement(account_id, amount, original_concept=c, normalized_concept=normalize(c), **extra) for c in concepts)
    app.classification.classify_pending()


def codes(app):
    with app.db.session() as s:
        rows = s.scalars(select(Transaction).order_by(Transaction.id)).all()
    return [(code(app, t.category_id), t.classification_status.value) for t in rows]


@pytest.mark.parametrize("text, key", [
    ("COMPRA TARJ. 5402XXXXXXXX1234 MERCADONA 2231 MADRID", "MERCADONA MADRID"),
    ("Pago en FARMACIA LÓPEZ 05/01/2026", "FARMACIA LOPEZ"), ("NETFLIX.COM", "NETFLIX.COM"), ("12345", "12345"),
    ("超市购物 0012", "超市购物")])
def test_concept_key(text, key):
    assert concept_key(text) == key


def test_words_are_matched_whole():
    assert contains("BAR PEPE", "BAR") and not contains("BARCELONA", "BAR") and contains("在超市购物", "超市")
    assert not can_learn("BIZUM") and can_learn("BIZUM A PEPE")


@pytest.mark.parametrize("text, sent", [
    ("COMPRA 4111111111111111 BAR PEPITO MADRID 12,50", "BAR PEPITO MADRID"),
    ("TRANSFERENCIA A JUAN PEREZ", None), ("BIZUM DE MARIA", None), ("NOMINA EMPRESA SL", None),
    ("RECIBO ES9121000418450200051332 GIMNASIO ANA GARCIA", "GIMNASIO GARCIA"), ("X@Y.COM TIENDA", None), ("123 45", None),
    ("微信转账 张三", None), ("超市", "超市")])
def test_only_the_shop_is_sent(text, sent):
    assert anonymize(text, ["Ana", "Nómina"]) == sent


@pytest.mark.parametrize("concept, amount, expected", [
    ("COMPRA MERCADONA 123", "-5", "food.supermarket"), ("REPSOL E.S. 22", "-5", "transport.fuel"),
    ("NETFLIX.COM", "-5", "leisure.subscriptions"), ("AMAZON PRIME ES", "-5", "leisure.subscriptions"),
    ("AMAZON EU SARL", "-5", None), ("UBER EATS", "-5", "food.delivery"), ("UBER TRIP", "-5", "transport.taxi"),
    ("FARMACIA GARCIA", "-5", "health.pharmacy"), ("NOMINA ENERO", "5", "income.salary"), ("NOMINA ENERO", "-5", None),
    ("ALGO RARO", "-5", None), ("BARCELONA DIA 5", "-5", None)])
def test_initial_rules(app, account_id, concept, amount, expected):
    add(app, account_id, concept, amount=amount, type="expense" if amount < "0" else "income")
    assert codes(app)[0][0] == expected


def test_user_decision_is_learned(app, account_id):
    add(app, account_id, "COMPRA BAZAR LI 01", "BAZAR LI 02", "OTRO SITIO")
    app.classification.set_rule_active(next(r.id for r in app.classification.rules() if r.pattern == "BAZAR"), False)
    add(app, account_id, "PELUQUERIA SOL 7", "PELUQUERIA SOL 8")
    pending = {(p.key, p.count) for p in app.classification.pending()}
    assert pending == {("OTRO SITIO", 1), ("PELUQUERIA SOL", 2)}
    gifts = category(app, "other.gifts")
    assert app.classification.resolve("PELUQUERIA SOL", "expense", gifts, merchant="Peluquería Sol") == 2
    add(app, account_id, "TARJ 99 PELUQUERIA SOL 9")
    assert codes(app)[-1] == ("other.gifts", "rule")
    # Cambiar de opinión actualiza la regla, no crea otra.
    with app.db.session() as s:
        last = s.scalars(select(Transaction.id).order_by(Transaction.id.desc())).first()
    app.classification.assign(Transaction, [last], category(app, "health.doctor"))
    assert len([r for r in app.classification.rules() if r.origin == "learned"]) == 1
    assert codes(app)[-1] == ("health.doctor", "user") and codes(app)[-2] == ("other.gifts", "user")


def test_generic_concepts_are_not_learned(app, account_id):
    add(app, account_id, "BIZUM")
    app.classification.resolve("BIZUM", "expense", category(app, "other.gifts"))
    add(app, account_id, "BIZUM")
    assert codes(app) == [("other.gifts", "user"), (None, "pending")]


def test_income_category_does_not_fit_an_expense(app, account_id):
    add(app, account_id, "COSA")
    fails("error.category_kind", app.classification.resolve, "COSA", "expense", category(app, "income.salary"))
    app.classification.set_unknown("COSA", "expense")
    assert app.classification.pending()[0].status == "unknown" and app.classification.pending_count() == 1


def test_user_rules(app, account_id):
    save, sports = app.classification.save_rule, category(app, "leisure.sports")
    add(app, account_id, "CLUB 1", "MERCADONA")
    save(match=RuleMatch.REGEX, pattern=r"^CLUB \d", category_id=sports)
    assert codes(app)[0] == ("leisure.sports", "rule")
    save(match=RuleMatch.KEYWORD, pattern="mercadona", category_id=sports)  # gana a la de partida
    add(app, account_id, "MERCADONA")
    assert codes(app)[1:] == [("food.supermarket", "rule"), ("leisure.sports", "rule")]
    for match, bad in ((RuleMatch.REGEX, "("), (RuleMatch.REGEX, ".*"), (RuleMatch.KEYWORD, " "), (RuleMatch.MERCHANT, "")):
        with pytest.raises(AppError):
            save(match=match, pattern=bad, category_id=sports)


def test_merchants(app, account_id):
    add(app, account_id, "AMZ MKTP 3", "AMAZON EU")
    amazon = next(m for m in app.classification.merchants() if m.name == "Amazon")
    app.classification.save_merchant("Amazon", ["AMAZON", "AMZN", "amz mktp"], None, amazon.id)
    with app.db.session() as s:
        assert set(s.scalars(select(Transaction.merchant_id))) == {amazon.id}
    fails("error.name_taken", app.classification.save_merchant, "amazón", [], None)
    fails("error.name_taken", app.classification.save_merchant, "Otro", ["AMZN"], None)


def test_categories_can_be_edited(app, account_id):
    food, save = category(app, "food"), app.categories.save
    wine = save({"es": "Vinos", "en": ""}, parent_id=food)
    assert app.categories.tree("zh")[1].children[-1].name == "Vinos"
    fails("error.category_depth", lambda: save({"es": "X"}, parent_id=wine))
    fails("error.name_taken", lambda: save({"es": "vinos"}, parent_id=food))
    fails("error.name_required", lambda: save({"es": " "}))
    save({"es": "Bodega", "zh": "酒"}, category_id=wine)
    assert app.categories.names(wine) == {"es": "Bodega", "zh": "酒"}
    save({"es": "Extras"}, kind=CategoryKind.INCOME)
    app.categories.set_active(food, False)
    add(app, account_id, "MERCADONA")
    assert codes(app) == [(None, "pending")]


# --- IA --------------------------------------------------------------------------------------
class Fake:
    model = "claude-opus-5-6"

    def __init__(self, answers):
        self.answers, self.seen = answers, []

    def classify(self, concepts, categories, language):
        self.seen.append((concepts, categories, language))
        return [ai.Answer(c, *self.answers[c]) for c in concepts if c in self.answers]


def test_ai_flow(app, account_id):
    add(app, account_id, "COMPRA 4111 KROXAN 77", "ZULIP SHOP", "MISTERIO", "BIZUM DE EVA")
    fake = Fake({"KROXAN": (AIStatus.IDENTIFIED, "leisure.sports", "Kroxan", 95, "Gimnasio"),
                 "ZULIP SHOP": (AIStatus.IDENTIFIED, "shopping.clothing", None, 60, "Quizá ropa"),
                 "MISTERIO": (AIStatus.UNKNOWN, None, None, 0, "")})
    answers = app.classification.ai_job("es", fake)()
    concepts, categories, _ = fake.seen[0]
    assert concepts == ["KROXAN", "MISTERIO", "ZULIP SHOP"]  # ni el Bizum ni números
    assert categories["food.supermarket"] == "Alimentación / Supermercado"
    assert app.classification.store_answers(answers) == 1
    assert codes(app) == [("leisure.sports", "ai"), (None, "ambiguous"), (None, "unknown"), (None, "pending")]
    suggestion = next(p for p in app.classification.pending() if p.key == "ZULIP SHOP")
    assert code(app, suggestion.suggestion_id) == "shopping.clothing" and suggestion.reason == "Quizá ropa"
    # Lo ya preguntado no se vuelve a preguntar, tampoco para movimientos nuevos.
    add(app, account_id, "KROXAN 99")
    assert codes(app)[-1] == ("leisure.sports", "ai") and app.classification.ai_job("es", fake) is None


def test_new_categories_make_old_answers_obsolete(app, account_id):
    add(app, account_id, "MISTERIO")
    app.classification.store_answers([ai.Answer("MISTERIO", AIStatus.UNKNOWN, None, None, 0, "")])
    assert app.classification.ai_questions() == []
    app.categories.save({"es": "Magia"})
    assert app.classification.ai_questions() == ["MISTERIO"]


def test_partial_answers_are_kept(app, account_id):
    add(app, account_id, *(f"TIENDA {chr(65 + n // 26)}{chr(65 + n % 26)}" for n in range(30)))

    class Fails(Fake):
        def classify(self, concepts, categories, language):
            if self.seen:
                raise AppError("error.ai_limit")
            self.seen.append(1)
            return [ai.Answer(c, AIStatus.UNKNOWN, None, None, 0, "") for c in concepts]
    assert len(app.classification.ai_job("es", Fails({}))()) == 25


def test_ai_answers_are_validated():
    names = {"food": "Comida"}
    text = json.dumps({"results": [
        {"number": 1, "status": "identified", "category": "food", "merchant": " A ", "confidence": 300, "reason": "r"},
        {"number": 2, "status": "identified", "category": "inventada", "merchant": "", "confidence": 99, "reason": ""},
        {"number": 9, "status": "identified", "category": "food", "merchant": "", "confidence": 99, "reason": ""}]})
    first, second = ai.interpret(text, ["A", "B"], names)
    assert (first.category, first.merchant, first.confidence) == ("food", "A", 100)
    assert (second.status, second.category) == (AIStatus.UNKNOWN, None)
    with pytest.raises(AppError):
        ai.interpret("{", ["A"], names)


def _status(cls, number):
    request = httpx2.Request("POST", "https://x")
    return cls("x", response=httpx2.Response(number, request=request), body=None)


@pytest.mark.parametrize("model", ai.MODELS)
def test_request_and_errors(monkeypatch, model):
    client, sent = ai.AnthropicClassifier("clave", model), {}

    def respond(outcome):
        def create(**request):
            sent.update(request)
            if isinstance(outcome, Exception):
                raise outcome
            return outcome
        client._client = SimpleNamespace(messages=SimpleNamespace(create=create),
                                         beta=SimpleNamespace(messages=SimpleNamespace(create=create)))
        return client.classify(["BAR"], {"food": "Comida"}, "es")

    body = json.dumps({"results": [{"number": 1, "status": "identified", "category": "food", "merchant": "",
                                    "confidence": 90, "reason": ""}]})
    ok = SimpleNamespace(stop_reason="end_turn", content=[SimpleNamespace(type="thinking"),
                                                          SimpleNamespace(type="text", text=body)])
    assert respond(ok)[0].category == "food"
    assert sent["model"] == model and '"BAR"' in sent["messages"][0]["content"]
    for outcome, key in ((SimpleNamespace(stop_reason="refusal", content=[]), "error.ai_response"),
                         (_status(anthropic.AuthenticationError, 401), "error.ai_key"),
                         (_status(anthropic.RateLimitError, 429), "error.ai_limit"),
                         (_status(anthropic.InternalServerError, 500), "error.ai_service"),
                         (anthropic.APIConnectionError(request=httpx2.Request("POST", "https://x")), "error.ai_connection")):
        fails(key, respond, outcome)


def test_import_is_classified(bank):  # noqa: F811
    rows = [[r[0], None, c, -1.0] for r, c in zip(bank.year, ("MERCADONA 1", "RAREZA", "RAREZA 2"))]
    batch = bank.start(bank.file(rows, HEADER[:4]))
    rows = bank.app.imports.rows(batch)
    assert [r.classification_status.value for r in rows] == ["rule", "pending", "pending"]
    bank.app.imports.set_category([rows[1].id], category(bank.app, "other.gifts"))
    assert [r.classification_status.value for r in bank.app.imports.rows(batch)] == ["rule", "user", "rule"]
    bank.app.imports.confirm(batch)
    assert all(t.category_id for t in bank.stored()) and any(t.merchant_id for t in bank.stored())
    with bank.app.db.session() as s:
        assert not s.scalars(select(AIClassificationCache)).all()
