"""Vínculos entre movimientos: traspasos, pagos de tarjeta, ahorro, efectivo y reembolsos."""
from collections.abc import Iterable

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from ..classification.concepts import concept_key
from ..core.enums import CardType, ClassificationStatus, LinkKind, LinkStatus, TransactionType
from ..core.errors import AppError
from ..db.engine import Database
from ..db.models import Account, Card, Transaction, Transfer
from ..finance.links import Item, Link, find_card_payments, find_refunds, find_transfers, says_transfer

_TYPES = {LinkKind.INTERNAL: TransactionType.TRANSFER, LinkKind.CARD_PAYMENT: TransactionType.CARD_PAYMENT,
          LinkKind.SAVINGS: TransactionType.SAVINGS, LinkKind.CASH: TransactionType.CASH_WITHDRAWAL}


class LinkService:
    def __init__(self, db: Database):
        self._db = db

    def detect(self) -> dict[str, int]:
        """Busca en lo que aún no está vinculado. Lo inequívoco se confirma; lo dudoso se propone; lo rechazado no vuelve."""
        with self._db.session() as s:
            existing = {(t.out_transaction_id, t.in_transaction_id): t for t in s.scalars(select(Transfer))}
            rejected = {pair for pair, t in existing.items() if t.status == LinkStatus.REJECTED}
            busy = {n for pair, t in existing.items() if t.status == LinkStatus.CONFIRMED for n in pair}
            cards = {c.id: c for c in s.scalars(select(Card).where(Card.type == CardType.CREDIT))}
            types = {a.id: a.type for a in s.scalars(select(Account))}
            items = [self._item(t, types, cards) for t in s.scalars(select(Transaction).where(Transaction.voided_at.is_(None)))]
            free = [i for i in items if i.id not in busy]
            links = find_transfers(free, rejected)
            busy |= {n for x in links for n in (x.out_id, x.in_id)}
            known = {c.id: (c.account_id, c.last4) for c in cards.values()}
            links += [x for x in find_card_payments(items, known, rejected) if x.out_id not in busy]
            links += [x for x in find_refunds(items, rejected) if x.in_id not in busy]
            count = {"confirmed": 0, "proposed": 0}
            for link in links:
                row = existing.get((link.out_id, link.in_id))
                if row is None:
                    row = self._add(s, link)
                    count["confirmed" if link.sure else "proposed"] += 1
                elif link.sure and row.status == LinkStatus.PROPOSED:
                    count["confirmed"] += 1
                if link.sure:
                    self._confirm(s, row)
            # Propuestas que ya no tienen sentido porque uno de los dos se ha vinculado con otro.
            wanted = {(x.out_id, x.in_id) for x in links}
            for pair, row in existing.items():
                if row.status == LinkStatus.PROPOSED and pair not in wanted:
                    s.delete(row)
        return count

    @staticmethod
    def _item(t: Transaction, types: dict[int, str], cards: dict[int, Card]) -> Item:
        # Lo que dice una regla no impide ver un traspaso si el texto lo nombra: «TRASPASO DE NOMINA» no es una nómina.
        settled = t.classification_status == ClassificationStatus.USER or \
            t.category_id is not None and not says_transfer(t.normalized_concept)
        return Item(t.id, t.operation_date, t.amount, t.currency, t.account_id, types[t.account_id], t.normalized_concept,
                    concept_key(t.normalized_concept), t.type, t.card_id if t.card_id in cards else None, t.merchant_id, settled)

    @staticmethod
    def _add(s: Session, link: Link) -> Transfer:
        row = Transfer(kind=link.kind, status=LinkStatus.PROPOSED, out_transaction_id=link.out_id,
                       in_transaction_id=link.in_id, card_id=link.card_id, confidence=link.confidence)
        s.add(row)
        s.flush()
        return row

    @staticmethod
    def _confirm(s: Session, row: Transfer) -> None:
        row.status = LinkStatus.CONFIRMED
        out, into = s.get(Transaction, row.out_transaction_id), s.get(Transaction, row.in_transaction_id or 0)
        if row.kind == LinkKind.REFUND:
            if into.category_id is None and out.category_id:
                into.category_id, into.classification_status = out.category_id, out.classification_status
            into.merchant_id = into.merchant_id or out.merchant_id
        else:
            for t in filter(None, (out, into)):
                t.type = _TYPES[row.kind]
        s.flush()

    def list(self, status: LinkStatus = LinkStatus.PROPOSED) -> list[tuple[Transfer, Transaction, Transaction | None]]:
        with self._db.session() as s:
            rows = s.scalars(select(Transfer).where(Transfer.status == status)).all()
            found = [(r, s.get(Transaction, r.out_transaction_id), s.get(Transaction, r.in_transaction_id or 0)) for r in rows]
        return sorted(found, key=lambda x: x[1].operation_date, reverse=True)

    def confirm(self, ids: Iterable[int]) -> None:
        with self._db.session() as s:
            for link_id in ids:
                row = s.get(Transfer, link_id)
                if row.kind != LinkKind.REFUND and self._linked(s, row.out_transaction_id, row.in_transaction_id, link_id):
                    raise AppError("error.already_linked")
                self._confirm(s, row)

    @staticmethod
    def _linked(s: Session, *ids: int | None) -> bool:
        *movements, own = ids
        wanted = [i for i in movements if i]
        return s.scalar(select(Transfer.id).where(
            Transfer.status == LinkStatus.CONFIRMED, Transfer.kind != LinkKind.REFUND, Transfer.id != own,
            or_(Transfer.out_transaction_id.in_(wanted), Transfer.in_transaction_id.in_(wanted))).limit(1)) is not None

    def reject(self, ids: Iterable[int]) -> None:
        """No se volverá a proponer. Si estaba confirmado, ambos vuelven a ser gasto e ingreso."""
        with self._db.session() as s:
            for link_id in ids:
                self._reject(s, s.get(Transfer, link_id))

    @staticmethod
    def _reject(s: Session, row: Transfer) -> None:
        if row.status == LinkStatus.CONFIRMED and row.kind != LinkKind.REFUND:
            s.get(Transaction, row.out_transaction_id).type = TransactionType.EXPENSE
            if row.in_transaction_id:
                s.get(Transaction, row.in_transaction_id).type = TransactionType.INCOME
        row.status = LinkStatus.REJECTED

    def release(self, s: Session, transaction_id: int) -> None:
        """Deshace sus vínculos porque el usuario ha cambiado su tipo o lo ha anulado."""
        for row in s.scalars(select(Transfer).where(Transfer.status != LinkStatus.REJECTED, or_(
                Transfer.out_transaction_id == transaction_id, Transfer.in_transaction_id == transaction_id))):
            self._reject(s, row)

    def link(self, first_id: int, second_id: int) -> None:
        """Vínculo hecho a mano entre dos movimientos de signo contrario."""
        with self._db.session() as s:
            out, into = sorted((s.get(Transaction, first_id), s.get(Transaction, second_id)), key=lambda t: t.amount)
            if not out.amount < 0 < into.amount or out.currency != into.currency:
                raise AppError("error.link_pair")
            cards = {c.id: c for c in s.scalars(select(Card).where(Card.type == CardType.CREDIT))}
            types = {a.id: a.type for a in s.scalars(select(Account))}
            if into.type == TransactionType.REFUND:
                kind, card = LinkKind.REFUND, None
            else:
                if -out.amount != into.amount:
                    raise AppError("error.link_pair")
                if self._linked(s, out.id, into.id, 0):
                    raise AppError("error.already_linked")
                kinds = {types[out.account_id], types[into.account_id]}
                card = into.card_id if into.card_id in cards else None
                kind = LinkKind.CARD_PAYMENT if card else LinkKind.CASH if "cash" in kinds else \
                    LinkKind.SAVINGS if kinds & {"savings", "investment"} else LinkKind.INTERNAL
            row = s.scalar(select(Transfer).where(Transfer.out_transaction_id == out.id, Transfer.in_transaction_id == into.id)) \
                or self._add(s, Link(kind, out.id, into.id, 100, True, card))
            row.kind = kind
            self._confirm(s, row)
