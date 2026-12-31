"""Aplicación de las reglas locales."""
import re
from dataclasses import dataclass, field

from ..core.enums import RuleMatch, RuleOrigin
from .concepts import concept_key

_ORIGIN = {RuleOrigin.USER: 0, RuleOrigin.LEARNED: 1, RuleOrigin.SYSTEM: 3}  # el 2 es la categoría del establecimiento
_MATCH = {RuleMatch.EXACT: 0, RuleMatch.MERCHANT: 1, RuleMatch.KEYWORD: 2, RuleMatch.REGEX: 3}


@dataclass(frozen=True)
class Rule:
    id: int
    match: RuleMatch
    origin: RuleOrigin
    category_id: int
    kind: str  # «expense» o «income»: una regla de ingresos no clasifica un gasto
    pattern: str = ""
    match_merchant_id: int | None = None
    merchant_id: int | None = None
    account_id: int | None = None
    user_id: int | None = None
    type: str | None = None
    priority: int = 0


@dataclass(frozen=True)
class MerchantInfo:
    id: int
    aliases: tuple[str, ...]
    category_id: int | None = None
    kind: str | None = None


@dataclass(frozen=True)
class Result:
    category_id: int | None = None
    merchant_id: int | None = None
    rule_id: int | None = None
    type: str | None = None


def contains(text: str, words: str) -> bool:
    """Palabras completas: «BAR» no está en «BARCELONA». En chino, que no separa palabras, basta con que aparezca."""
    if not words.isascii():
        return words in text
    return re.search(rf"(?<![A-Z0-9]){re.escape(words)}(?![A-Z0-9])", text) is not None


@dataclass
class Matcher:
    rules: list[Rule]
    merchants: list[MerchantInfo]
    _regex: dict[int, re.Pattern] = field(default_factory=dict)

    def __post_init__(self):
        self.rules = sorted(self.rules, key=lambda r: (
            -r.priority, _ORIGIN[r.origin], _MATCH[r.match], r.account_id is None and r.user_id is None,
            -len(r.pattern), r.id))
        self.aliases = sorted(((a, m) for m in self.merchants for a in m.aliases), key=lambda p: -len(p[0]))
        self._regex = {r.id: re.compile(r.pattern) for r in self.rules if r.match == RuleMatch.REGEX}

    def merchant(self, normalized: str) -> MerchantInfo | None:
        return next((m for alias, m in self.aliases if contains(normalized, alias)), None)

    def classify(self, normalized: str, kind: str, account_id: int | None = None, user_id: int | None = None) -> Result:
        merchant, key = self.merchant(normalized), concept_key(normalized)
        merchant_id = merchant.id if merchant else None
        for rule in self.rules:
            if rule.origin == RuleOrigin.SYSTEM and rule.priority <= 0 and merchant and merchant.category_id and \
                    merchant.kind == kind:
                break
            if rule.kind == kind and rule.account_id in (None, account_id) and rule.user_id in (None, user_id) and \
                    self._matches(rule, normalized, key, merchant_id):
                return Result(rule.category_id, rule.merchant_id or merchant_id, rule.id, rule.type)
        if merchant and merchant.category_id and merchant.kind == kind:
            return Result(merchant.category_id, merchant_id)
        return Result(merchant_id=merchant_id)

    def _matches(self, rule: Rule, normalized: str, key: str, merchant_id: int | None) -> bool:
        match rule.match:
            case RuleMatch.EXACT:
                return rule.pattern in (normalized, key)
            case RuleMatch.KEYWORD:
                return contains(normalized, rule.pattern)
            case RuleMatch.REGEX:
                return self._regex[rule.id].search(normalized) is not None
        return merchant_id is not None and rule.match_merchant_id == merchant_id
