"""Qué movimientos son la misma operación vista desde dos sitios. Solo se da por seguro lo inequívoco."""
import re
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal

from ..core.enums import AccountType, LinkKind, TransactionType

NEAR = timedelta(days=3)
REFUND_WINDOW = timedelta(days=180)
CARD_WINDOW = timedelta(days=62)
_TRANSFER = re.compile(r"\b(TRANSF\w*|TRASPASO\w*|TRF|TRANSFER\w*|MOVIMIENTO ENTRE CUENTAS|APORTACION|AHORRO|SAVINGS|INGRESO EFECTIVO)\b|转账|转存|储蓄")
_CASH = re.compile(r"\b(REINTEGRO\w*|CAJERO\w*|RETIRADA|DISPOSICION EFECTIVO|ATM|CASH WITHDRAWAL)\b|取款|取现")
_CARD = re.compile(r"\b(LIQUIDACION|RECIBO|CARGO|PAGO|EXTRACTO|ADEUDO|CREDIT CARD)\b.*\b(TARJETAS?|VISA|MASTERCARD|AMEX|CREDITO|PAYMENT)\b|信用卡还款")
_PURCHASE = re.compile(r"\b(COMPRA|CON|EN)\b")
# Palabras de un cargo de tarjeta. Si sobra alguna, puede ser una compra: «PAGO TARJETA BAR PEPE».
_CARD_WORDS = set("""LIQUIDACION RECIBO CARGO PAGO EXTRACTO ADEUDO TARJETA TARJETAS VISA MASTERCARD AMEX CREDITO CREDIT CARD PAYMENT
DE DEL LA SU MES MENSUAL PERIODO NUM N CLASSIC ORO GOLD ENERO FEBRERO MARZO ABRIL MAYO JUNIO JULIO AGOSTO SEPTIEMBRE OCTUBRE
NOVIEMBRE DICIEMBRE 信用卡还款""".split())
_PAID = re.compile(r"\b(PAGO|RECIBO|LIQUIDACION|ADEUDO|PAYMENT|INGRESO)\b|还款")
_REFUND = re.compile(r"\b(DEVOLUCION\w*|DEVOL|REEMBOLSO\w*|ABONO COMPRA|ANULACION|RETROCESION|REFUND\w*|REVERSAL)\b|退款|退货")
_TAXES = re.compile(r"\b(AEAT|HACIENDA|TRIBUT\w*|IRPF|IMPUESTOS?|IVA|RENTA)\b")
_FEE = re.compile(r"\b(COMISION\w*|COM|FEE)\b")


def guess_type(concept: str, amount: Decimal, credit_card: bool = False) -> TransactionType:
    """Tipo inicial de una fila importada. El usuario lo ve y lo puede cambiar en la revisión."""
    if amount > 0:
        if credit_card:
            return TransactionType.CARD_PAYMENT if _PAID.search(concept) and not _REFUND.search(concept) else TransactionType.REFUND
        return TransactionType.REFUND if _REFUND.search(concept) and not _TAXES.search(concept) else TransactionType.INCOME
    if _CASH.search(concept) and not _FEE.search(concept):
        return TransactionType.CASH_WITHDRAWAL
    return TransactionType.EXPENSE


@dataclass(frozen=True)
class Item:
    id: int
    day: date
    amount: Decimal
    currency: str
    account_id: int
    account_type: str
    concept: str
    key: str
    type: str
    card_id: int | None = None  # solo tarjetas de crédito: tienen movimientos propios
    merchant_id: int | None = None
    settled: bool = False  # ya se sabe que es un gasto o un ingreso corriente

    @property
    def ledger(self) -> tuple[str, int]:
        return ("card", self.card_id) if self.card_id else ("account", self.account_id)


@dataclass(frozen=True)
class Link:
    kind: LinkKind
    out_id: int
    in_id: int | None
    confidence: int
    sure: bool
    card_id: int | None = None


def find_transfers(items: Iterable[Item], rejected: set[tuple[int, int | None]] = frozenset()) -> list[Link]:
    """Sale de una cuenta y entra lo mismo en otra, con tres días de margen."""
    outs, ins = [], defaultdict(list)
    for i in items:
        if i.type in (TransactionType.REFUND, TransactionType.CASH_WITHDRAWAL) and i.amount > 0 or \
                i.settled and i.type in (TransactionType.EXPENSE, TransactionType.INCOME):
            continue
        if i.amount < 0:
            outs.append(i)
        elif i.amount > 0:
            ins[i.amount, i.currency].append(i)
    pairs, rivals = [], defaultdict(int)
    for out in outs:
        for into in ins.get((-out.amount, out.currency), ()):
            if into.ledger != out.ledger and abs(into.day - out.day) <= NEAR and (out.id, into.id) not in rejected:
                hints = _hint(out) + _hint(into)
                pairs.append((-hints, abs(into.day - out.day), out, into))
                rivals["out", out.id] += 1
                rivals["in", into.id] += 1
    links, used = [], set()
    for hints, _, out, into in sorted(pairs, key=lambda p: (p[0], p[1], p[2].id, p[3].id)):
        if ("out", out.id) in used or ("in", into.id) in used:
            continue
        used |= {("out", out.id), ("in", into.id)}
        alone = rivals["out", out.id] == rivals["in", into.id] == 1
        kinds = {out.account_type, into.account_type}
        kind = LinkKind.CARD_PAYMENT if into.card_id else LinkKind.CASH if AccountType.CASH in kinds else \
            LinkKind.SAVINGS if kinds & {AccountType.SAVINGS, AccountType.INVESTMENT} else LinkKind.INTERNAL
        links.append(Link(kind, out.id, into.id, 40 - hints * 25 + (10 if alone else 0), alone and hints == -2, into.card_id))
    return links


def says_transfer(concept: str) -> bool:
    return bool(_TRANSFER.search(concept))


def _hint(item: Item) -> int:
    """1 si el propio texto o el tipo dicen que es un traspaso."""
    return int(item.type not in (TransactionType.EXPENSE, TransactionType.INCOME) or
               any(p.search(item.concept) for p in (_TRANSFER, _CASH, _CARD)))


def find_card_payments(items: list[Item], cards: dict[int, tuple[int, str | None]],
                       rejected: set[tuple[int, int | None]] = frozenset()) -> list[Link]:
    """Cargo mensual de una tarjeta en la cuenta. `cards`: {tarjeta de crédito: (cuenta, últimos 4)}.

    Solo es seguro si las compras de esa tarjeta están importadas: si no, quitarlo de los gastos los haría desaparecer.
    """
    purchases = defaultdict(list)
    for i in items:
        if i.card_id and i.amount < 0:
            purchases[i.card_id].append(i.day)
    links = []
    for i in items:
        if i.card_id or i.amount >= 0 or not _CARD.search(i.concept) or _PURCHASE.search(i.concept) or (i.id, None) in rejected:
            continue
        own = {c: last4 for c, (account, last4) in cards.items() if account == i.account_id}
        named = [c for c, last4 in own.items() if last4 and re.search(rf"(?<!\d){last4}(?!\d)|[X*]{last4}", i.concept)]
        chosen = named or list(own)
        if len(chosen) == 1:
            known = any(timedelta(0) <= i.day - day <= CARD_WINDOW for day in purchases[chosen[0]])
            known = known and not {w for w in re.findall(r"\w+", i.concept) if not re.search(r"\d", w)} - _CARD_WORDS
            links.append(Link(LinkKind.CARD_PAYMENT, i.id, None, 90 if known else 50, known, chosen[0]))
    return links


def find_refunds(items: list[Item], rejected: set[tuple[int, int | None]] = frozenset()) -> list[Link]:
    """La compra a la que corresponde cada reembolso: mismo comercio y no mayor que ella."""
    bought = defaultdict(list)
    for i in items:
        if i.type == TransactionType.EXPENSE:
            bought[i.ledger, i.currency].append(i)
    links = []
    for refund in (i for i in items if i.type == TransactionType.REFUND):
        words = _REFUND.sub("", refund.concept).split()
        found = [p for p in bought[refund.ledger, refund.currency]
                 if timedelta(0) <= refund.day - p.day <= REFUND_WINDOW and -p.amount >= refund.amount
                 and (p.id, refund.id) not in rejected
                 and (p.merchant_id is not None and p.merchant_id == refund.merchant_id
                      or set(p.key.split()) <= set(words) and len(p.key) > 3)]
        if found:
            exact = [p for p in found if -p.amount == refund.amount]
            best = max(exact or found, key=lambda p: p.day)
            links.append(Link(LinkKind.REFUND, best.id, refund.id, 90 if len(exact) == 1 else 60, len(exact) == 1))
    return links
