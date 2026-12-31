"""Clasificación de filas y movimientos: reglas, respuestas de la IA y decisiones del usuario."""
import hashlib
import json
import re
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from ..classification import ai
from ..classification.concepts import anonymize, can_learn, concept_key
from ..classification.rules import Matcher, MerchantInfo, Rule
from ..core.enums import (AIStatus, BatchStatus, CategoryKind, ClassificationStatus, RuleMatch, RuleOrigin,
                          TransactionType)
from ..core.errors import AppError
from ..db.engine import Database
from ..db.models import (Account, AIClassificationCache, Category, ClassificationRule, ImportBatch, ImportFile, Merchant,
                         MerchantAlias, StagedTransaction, Transaction, User)
from ..importing.values import normalize
from .categories import category_name
from .secrets import get_secret
from .settings import SettingsService

AI_KEY = "anthropic_api_key"
CLASSIFIABLE = (TransactionType.EXPENSE, TransactionType.INCOME, TransactionType.REFUND)
_OPEN = (ClassificationStatus.PENDING, ClassificationStatus.AMBIGUOUS, ClassificationStatus.UNKNOWN)
type Row = StagedTransaction | Transaction


@dataclass
class PendingConcept:
    """Un concepto por clasificar. Sin importes, a propósito."""
    key: str
    kind: str
    sample: str
    count: int = 0
    status: str = ClassificationStatus.PENDING
    suggestion_id: int | None = None
    merchant: str = ""
    reason: str = ""
    rows: list[Row] = field(default_factory=list, repr=False)


def _kind(row: Row) -> str:
    """Un reembolso pertenece a la categoría del gasto que devuelve."""
    return CategoryKind.INCOME if row.type == TransactionType.INCOME else CategoryKind.EXPENSE


class ClassificationService:
    def __init__(self, db: Database, settings: SettingsService):
        self._db, self._settings = db, settings

    # --- reglas --------------------------------------------------------------------------
    @staticmethod
    def _matcher(s: Session) -> Matcher:
        kinds = {c.id: c.kind for c in s.scalars(select(Category).where(Category.active))}
        rules = [Rule(r.id, r.match, r.origin, r.category_id, kinds[r.category_id], r.pattern or "", r.match_merchant_id,
                      r.merchant_id, r.account_id, r.user_id, r.transaction_type, r.priority)
                 for r in s.scalars(select(ClassificationRule).where(ClassificationRule.active)) if r.category_id in kinds]
        merchants = [MerchantInfo(m.id, tuple(a.normalized_concept for a in m.aliases),
                                  m.default_category_id if m.default_category_id in kinds else None,
                                  kinds.get(m.default_category_id))
                     for m in s.scalars(select(Merchant).options(selectinload(Merchant.aliases)))]
        return Matcher(rules, merchants)

    @staticmethod
    def _open_rows(s: Session) -> list[Row]:
        """Sin clasificar: movimientos guardados y filas de la importación en revisión."""
        staged = select(StagedTransaction).join(ImportFile, StagedTransaction.import_file_id == ImportFile.id).join(
            ImportBatch).where(ImportBatch.status == BatchStatus.REVIEW,
                               StagedTransaction.classification_status.in_(_OPEN),
                               StagedTransaction.type.in_(CLASSIFIABLE), StagedTransaction.normalized_concept.is_not(None))
        stored = select(Transaction).where(Transaction.classification_status.in_(_OPEN), Transaction.voided_at.is_(None),
                                           Transaction.type.in_(CLASSIFIABLE))
        return [*s.scalars(stored), *s.scalars(staged)]

    def classify_pending(self) -> int:
        """Aplica reglas y respuestas ya conocidas. No toca lo que ha decidido el usuario."""
        with self._db.session() as s:
            return self._classify(s, self._open_rows(s))

    def _classify(self, s: Session, rows: Iterable[Row]) -> int:
        matcher, answers, private = self._matcher(s), self._answers(s), self._private(s)
        done, cache = 0, {}
        for row in rows:
            user = getattr(row, "user_id", None)
            index = (row.normalized_concept, _kind(row), row.account_id, user)
            if index not in cache:
                cache[index] = (matcher.classify(*index), answers.get(anonymize(row.normalized_concept, private) or ""))
            result, answer = cache[index]
            row.merchant_id = row.merchant_id or result.merchant_id
            if result.category_id:
                row.category_id, row.classification_status = result.category_id, ClassificationStatus.RULE
                if isinstance(row, Transaction):
                    row.rule_id, row.classification_confidence = result.rule_id, Decimal(100)
                if result.type and result.type != row.type and self._type_fits(result.type, row.amount):
                    row.type = TransactionType(result.type)
                done += 1
            elif answer:
                done += self._apply_answer(s, row, answer)
        return done

    @staticmethod
    def _type_fits(type_: str, amount: Decimal) -> bool:
        return amount <= 0 if type_ == TransactionType.EXPENSE else \
            amount >= 0 or type_ not in (TransactionType.INCOME, TransactionType.REFUND)

    def _apply_answer(self, s: Session, row: Row, answer: AIClassificationCache) -> bool:
        category = s.get(Category, answer.category_id) if answer.category_id else None
        sure = answer.status == AIStatus.IDENTIFIED and answer.confidence >= self._threshold and category and \
            category.active and category.kind == _kind(row)
        if sure:
            row.category_id, row.classification_status = category.id, ClassificationStatus.AI
            if isinstance(row, Transaction):
                row.classification_confidence = answer.confidence
            if answer.merchant_name and not row.merchant_id:
                row.merchant_id = self._merchant(s, answer.merchant_name).id
        else:
            row.classification_status = ClassificationStatus.UNKNOWN if answer.status == AIStatus.UNKNOWN \
                else ClassificationStatus.AMBIGUOUS
        return bool(sure)

    @staticmethod
    def _merchant(s: Session, name: str) -> Merchant:
        name = " ".join(name.split())[:120]
        for merchant in s.scalars(select(Merchant)):
            if normalize(merchant.name) == normalize(name):
                return merchant
        merchant = Merchant(name=name)
        s.add(merchant)
        s.flush()
        return merchant

    # --- bandeja del usuario -------------------------------------------------------------
    def pending_count(self) -> int:
        with self._db.session() as s:
            return s.scalar(select(func.count()).select_from(Transaction).where(
                Transaction.classification_status.in_(_OPEN), Transaction.voided_at.is_(None),
                Transaction.type.in_(CLASSIFIABLE)))

    def pending(self) -> list[PendingConcept]:
        with self._db.session() as s:
            return self._pending(s)

    def _pending(self, s: Session) -> list[PendingConcept]:
        groups: dict[tuple[str, str], PendingConcept] = {}
        answers, private = self._answers(s), self._private(s)
        for row in self._open_rows(s):
            index = (concept_key(row.normalized_concept), _kind(row))
            if index not in groups:
                sample = row.original_concept if isinstance(row, Transaction) else row.concept
                group = groups[index] = PendingConcept(*index, sample=sample, status=row.classification_status)
                if answer := answers.get(anonymize(row.normalized_concept, private) or ""):
                    group.suggestion_id, group.reason = answer.category_id, answer.reason or ""
                    group.merchant = answer.merchant_name or ""
            groups[index].count += 1
            groups[index].rows.append(row)
        return sorted(groups.values(), key=lambda g: (-g.count, g.key))

    def resolve(self, key: str, kind: str, category_id: int, remember: bool = True, merchant: str = "") -> int:
        """Clasifica todos los pendientes de ese concepto y, si procede, crea la regla para los futuros."""
        with self._db.session() as s:
            category = s.get(Category, category_id)
            if category is None or category.kind != kind:
                raise AppError("error.category_kind")
            group = next((g for g in self._pending(s) if (g.key, g.kind) == (key, kind)), None)
            merchant_id = self._merchant(s, merchant).id if merchant.strip() else None
            for row in group.rows if group else ():
                row.category_id, row.classification_status = category_id, ClassificationStatus.USER
                row.merchant_id = merchant_id or row.merchant_id
            if remember:
                self._learn(s, key, category_id, merchant_id)
            return len(group.rows) if group else 0

    def set_unknown(self, key: str, kind: str) -> None:
        with self._db.session() as s:
            for group in self._pending(s):
                if (group.key, group.kind) == (key, kind):
                    for row in group.rows:
                        row.classification_status = ClassificationStatus.UNKNOWN

    def assign(self, model: type[Row], ids: Iterable[int], category_id: int | None, remember: bool = True) -> None:
        """Cambia la categoría de filas o movimientos concretos y aprende de ello."""
        with self._db.session() as s:
            category = s.get(Category, category_id) if category_id else None
            rows = list(s.scalars(select(model).where(model.id.in_(list(ids)))))
            for row in rows:
                if category and row.type in CLASSIFIABLE and category.kind != _kind(row):
                    raise AppError("error.category_kind")
                row.category_id = category_id
                row.classification_status = ClassificationStatus.USER if category else ClassificationStatus.PENDING
                if isinstance(row, Transaction):
                    row.rule_id = row.classification_confidence = None
            if category and remember:
                for key in {concept_key(r.normalized_concept) for r in rows if r.normalized_concept}:
                    self._learn(s, key, category_id)
                s.flush()
                self._classify(s, self._open_rows(s))

    @staticmethod
    def _learn(s: Session, key: str, category_id: int, merchant_id: int | None = None) -> None:
        if not can_learn(key):
            return
        kind = s.get(Category, category_id).kind
        rule = next((r for r in s.scalars(select(ClassificationRule).where(
            ClassificationRule.origin == RuleOrigin.LEARNED, ClassificationRule.pattern == key))
            if s.get(Category, r.category_id).kind == kind), None)
        if rule is None:
            rule = ClassificationRule(match=RuleMatch.EXACT, pattern=key, origin=RuleOrigin.LEARNED)
            s.add(rule)
        rule.category_id, rule.active, rule.merchant_id = category_id, True, merchant_id or rule.merchant_id

    # --- gestión de reglas y establecimientos --------------------------------------------
    def rules(self) -> list[ClassificationRule]:
        with self._db.session() as s:
            rows = list(s.scalars(select(ClassificationRule)))
        order = {RuleOrigin.USER: 0, RuleOrigin.LEARNED: 1, RuleOrigin.SYSTEM: 2}
        return sorted(rows, key=lambda r: (order[r.origin], r.pattern or "", r.id))

    def save_rule(self, *, match: RuleMatch, pattern: str, category_id: int, account_id: int | None = None,
                  match_merchant_id: int | None = None, rule_id: int | None = None) -> int:
        """Las de partida, al modificarlas, pasan a ser del usuario y ganan prioridad."""
        if match == RuleMatch.REGEX:
            pattern = pattern.strip()
            try:
                if not pattern or re.compile(pattern).search(""):
                    raise AppError("error.rule_pattern")  # coincidiría con todo
            except re.error as e:
                raise AppError("error.rule_pattern") from e
        elif match != RuleMatch.MERCHANT:
            pattern = normalize(pattern)
            if len(pattern) < 2:
                raise AppError("error.rule_pattern")
        elif match_merchant_id is None:
            raise AppError("error.rule_pattern")
        with self._db.session() as s:
            if s.get(Category, category_id) is None:
                raise AppError("error.not_found")
            rule = s.get(ClassificationRule, rule_id) if rule_id else ClassificationRule()
            rule.match, rule.category_id, rule.account_id = match, category_id, account_id
            rule.pattern = None if match == RuleMatch.MERCHANT else pattern
            rule.match_merchant_id = match_merchant_id if match == RuleMatch.MERCHANT else None
            rule.origin = RuleOrigin.USER
            s.add(rule)
            s.flush()
            self._classify(s, self._open_rows(s))
            return rule.id

    def set_rule_active(self, rule_id: int, active: bool) -> None:
        with self._db.session() as s:
            s.get(ClassificationRule, rule_id).active = active

    def merchants(self) -> list[Merchant]:
        with self._db.session() as s:
            rows = list(s.scalars(select(Merchant).options(selectinload(Merchant.aliases))))
        return sorted(rows, key=lambda m: normalize(m.name))

    def save_merchant(self, name: str, aliases: Iterable[str], category_id: int | None, merchant_id: int | None = None) -> int:
        name = " ".join(name.split())[:120]
        wanted = {a for a in map(normalize, aliases) if a}
        if not name:
            raise AppError("error.name_required")
        if any(len(a) < 2 for a in wanted):
            raise AppError("error.rule_pattern")
        with self._db.session() as s:
            for other in s.scalars(select(Merchant)):
                if other.id != merchant_id and normalize(other.name) == normalize(name):
                    raise AppError("error.name_taken", name=other.name)
            taken = s.scalar(select(MerchantAlias).where(MerchantAlias.normalized_concept.in_(wanted),
                                                         MerchantAlias.merchant_id != (merchant_id or 0)))
            if taken:
                raise AppError("error.name_taken", name=taken.normalized_concept)
            merchant = s.get(Merchant, merchant_id, options=[selectinload(Merchant.aliases)]) if merchant_id else Merchant()
            merchant.name, merchant.default_category_id = name, category_id
            s.add(merchant)
            merchant.aliases = [a for a in merchant.aliases if a.normalized_concept in wanted] + [
                MerchantAlias(normalized_concept=a) for a in sorted(wanted - {a.normalized_concept for a in merchant.aliases})]
            s.flush()
            self._classify(s, self._open_rows(s))
            self._link_merchant(s, merchant)
            return merchant.id

    def _link_merchant(self, s: Session, merchant: Merchant) -> None:
        """Movimientos ya guardados que ahora se reconocen de este comercio."""
        matcher = self._matcher(s)
        for row in s.scalars(select(Transaction).where(Transaction.merchant_id.is_(None))):
            found = matcher.merchant(row.normalized_concept)
            if found and found.id == merchant.id:
                row.merchant_id = merchant.id

    # --- IA ------------------------------------------------------------------------------
    @property
    def _threshold(self) -> int:
        return self._settings.get("ai_confidence")

    def ai_enabled(self) -> bool:
        return self._settings.get("ai_enabled") and bool(get_secret(AI_KEY))

    @staticmethod
    def _private(s: Session) -> list[str]:
        """Nombres de las personas y de las cuentas: se quitan de lo que se envía."""
        return [*s.scalars(select(User.name)), *s.scalars(select(Account.name))]

    @staticmethod
    def _taxonomy(s: Session, language: str) -> dict[str, str]:
        rows = s.scalars(select(Category).where(Category.active).options(selectinload(Category.translations))
                         .order_by(Category.kind, Category.code)).all()
        names = {c.id: category_name(c, language) for c in rows}
        return {c.code: f"{names[c.parent_id]} / {names[c.id]}" if c.parent_id in names else names[c.id] for c in rows}

    @staticmethod
    def _hash(s: Session) -> str:
        """Cambia si cambian las categorías: las respuestas antiguas podrían no valer."""
        codes = sorted(s.scalars(select(Category.code).where(Category.active)))
        return hashlib.sha256(json.dumps(codes).encode()).hexdigest()

    def _answers(self, s: Session) -> dict[str, AIClassificationCache]:
        rows = s.scalars(select(AIClassificationCache).where(AIClassificationCache.taxonomy_hash == self._hash(s))
                         .order_by(AIClassificationCache.id))
        return {r.concept: r for r in rows}

    def ai_questions(self) -> list[str]:
        """Conceptos que faltan por consultar, exactamente como se enviarían."""
        with self._db.session() as s:
            known, private = self._answers(s), self._private(s)
            found = {anonymize(r.normalized_concept, private) for r in self._open_rows(s)}
        return sorted(found - known.keys() - {None})

    def ai_job(self, language: str, classifier: ai.Classifier | None = None) -> Callable[[], list[ai.Answer]] | None:
        """Función sin acceso a la base, para ejecutarla en otro hilo. None si no hay nada que preguntar."""
        questions = self.ai_questions()
        if not questions:
            return None
        if classifier is None:
            key = get_secret(AI_KEY)
            if not key:
                raise AppError("error.ai_key")
            classifier = ai.AnthropicClassifier(key, self._settings.get("ai_model"))
        with self._db.session() as s:
            taxonomy = self._taxonomy(s, language)

        def run() -> list[ai.Answer]:
            answers = []
            for start in range(0, len(questions), ai.BATCH):
                try:
                    answers += classifier.classify(questions[start:start + ai.BATCH], taxonomy, language)
                except AppError:
                    if not answers:
                        raise
                    break  # se aprovecha lo ya respondido; el resto se puede volver a pedir
            return answers
        return run

    def store_answers(self, answers: Iterable[ai.Answer]) -> int:
        """Guarda las respuestas y clasifica con ellas. Devuelve cuántas filas quedan clasificadas."""
        with self._db.session() as s:
            codes = dict(s.execute(select(Category.code, Category.id)).all())
            known, taxonomy = self._answers(s), self._hash(s)
            for a in answers:
                if a.concept not in known:
                    s.add(AIClassificationCache(
                        concept=a.concept, provider=ai.PROVIDER, model=self._settings.get("ai_model"),
                        taxonomy_hash=taxonomy, status=a.status, category_id=codes.get(a.category),
                        merchant_name=a.merchant, confidence=Decimal(a.confidence), reason=a.reason))
            s.flush()
            return self._classify(s, self._open_rows(s))
