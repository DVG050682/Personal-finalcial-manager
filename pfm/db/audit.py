"""Anota en `audit_log` los cambios hechos a través de la sesión ORM."""
from datetime import date
from decimal import Decimal
from enum import Enum

from sqlalchemy import event, insert, inspect
from sqlalchemy.orm import Session

from ..core.enums import AuditAction, Origin
from . import models as m

AUDITED = (m.User, m.Bank, m.Account, m.Card, m.BankProfile, m.Transaction, m.TransactionShare, m.Transfer, m.Category,
           m.CategoryTranslation, m.Merchant, m.ClassificationRule, m.RecurringExpense, m.ScheduledPayment, m.Budget,
           m.Setting)
SKIPPED = {"created_at", "updated_at"}
HIDDEN = {"iban_hash"}
COLLECTIONS = {m.Account: ("holders",)}


def _plain(value):
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, date):  # incluye datetime
        return value.isoformat()
    return value


def _changes(obj, action: AuditAction) -> dict:
    state, result = inspect(obj), {}
    for column in state.mapper.column_attrs:
        name = column.key
        if name in SKIPPED:
            continue
        current = getattr(obj, name)
        if action is AuditAction.UPDATE:
            history = state.attrs[name].history
            if not history.has_changes():
                continue
            pair = [history.deleted[0] if history.deleted else None, current]
            if pair[0] == pair[1]:
                continue
        elif current is None:
            continue
        else:
            pair = [None, current] if action is AuditAction.CREATE else [current, None]
        result[name] = ["***" if v is not None and name in HIDDEN else _plain(v) for v in pair]
    for name in COLLECTIONS.get(type(obj), ()):
        history = state.attrs[name].history
        if history.added or history.deleted:
            kept = [o.id for o in history.unchanged]
            result[name] = [sorted(kept + [o.id for o in history.deleted]), sorted(kept + [o.id for o in history.added])]
    return result


@event.listens_for(Session, "after_flush")
def _record(session: Session, _context) -> None:
    rows = []
    for objects, action in ((session.new, AuditAction.CREATE), (session.dirty, AuditAction.UPDATE),
                            (session.deleted, AuditAction.DELETE)):
        for obj in objects:
            if not isinstance(obj, AUDITED):
                continue
            if action is AuditAction.CREATE and isinstance(obj, m.Transaction) and obj.origin == Origin.IMPORTED:
                continue  # su alta ya consta en el lote y en `transaction_sources`
            if changes := _changes(obj, action):
                key = "/".join(str(v) for v in inspect(obj).mapper.primary_key_from_instance(obj))
                rows.append({"entity": obj.__tablename__, "entity_id": key, "action": action, "changes": changes})
    if rows:
        session.execute(insert(m.AuditLog), rows)
