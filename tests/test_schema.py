"""El esquema creado por las migraciones y las garantías que da la propia base."""
import re
import sqlite3
from contextlib import closing
from datetime import date
from decimal import Decimal

import pytest
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from conftest import movement
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError

from pfm.core.enums import (AuditAction, BatchStatus, FileFormat, ImportFileStatus, ImportMode, LinkKind, LinkStatus,
                            PaymentStatus, StagedDecision, TransactionType)
from pfm.db.engine import make_engine
from pfm.db.models import (AuditLog, Base, ImportBatch, ImportFile, ScheduledPayment, StagedTransaction, Transaction,
                           TransactionShare, TransactionSource, Transfer, User)


def _schema(engine):
    with engine.connect() as c:
        rows = c.execute(text("SELECT name, sql FROM sqlite_master WHERE type IN ('table', 'index') "
                              "AND sql IS NOT NULL AND name <> 'alembic_version'"))
        # El orden de las restricciones dentro de una tabla no importa.
        return {name: sorted(_parts(re.sub(r"\s+", " ", sql).replace('"', ""))) for name, sql in rows}


def _parts(sql):
    """Columnas y restricciones: lo que separan las comas de primer nivel."""
    depth, parts = 0, [""]
    for char in sql[sql.index("("):].strip("() ") if sql.startswith("CREATE TABLE") else sql:
        depth += (char == "(") - (char == ")")
        if char == "," and depth == 0:
            parts.append("")
        else:
            parts[-1] += char
    return [p.strip(" )(") for p in parts]


def test_migrations_match_models(app, tmp_path):
    with app.db.engine.connect() as c:
        assert compare_metadata(MigrationContext.configure(c, opts={"compare_type": False}), Base.metadata) == []
    direct = make_engine(tmp_path / "direct.sqlite")
    Base.metadata.create_all(direct)
    expected, actual = _schema(direct), _schema(app.db.engine)
    direct.dispose()
    assert actual == expected  # incluye los CHECK, que compare_metadata no mira


def test_amounts_are_exact(app, account_id):
    with app.db.session() as s:
        s.add_all(movement(account_id, "-0.10") for _ in range(30))
    with app.db.session() as s:
        assert s.scalar(select(func.sum(Transaction.amount))) == Decimal("-3.00")
        assert s.execute(text("SELECT DISTINCT amount FROM transactions")).scalars().all() == [-1000]


def test_identical_movements_are_allowed(app, account_id):
    """Dos cafés iguales el mismo día no son un duplicado."""
    with app.db.session() as s:
        s.add_all([movement(account_id), movement(account_id)])
    assert app.people.transaction_count() == 2


@pytest.mark.parametrize("bad", [
    dict(amount=Decimal("5")), dict(type=TransactionType.INCOME), dict(type=TransactionType.REFUND),
    dict(currency="EURO"), dict(accrual_start=date(2026, 1, 1)), dict(original_amount=Decimal("1")),
    dict(accrual_start=date(2026, 2, 1), accrual_end=date(2026, 1, 1)), dict(account_id=999), dict(category_id=999),
    dict(ownership="individual")])
def test_inconsistent_movements_are_rejected(app, account_id, bad):
    with pytest.raises(IntegrityError), app.db.session() as s:
        s.add(movement(**{"account_id": account_id} | bad))


def test_real_amount_is_rejected_even_from_sql(app, account_id):
    with app.db.session() as s:
        s.add(movement(account_id))
    with pytest.raises(IntegrityError), app.db.session() as s:
        s.execute(text("UPDATE transactions SET amount = -12.5"))


def test_unknown_enum_value_is_rejected_by_database(app, account_id):
    with app.db.session() as s:
        s.add(movement(account_id))
    with pytest.raises(IntegrityError), app.db.session() as s:
        s.execute(text("UPDATE transactions SET type = 'other'"))


def _file(sha="a" * 64, status=ImportFileStatus.READ):
    return ImportFile(original_name="enero.csv", source_path="C:/enero.csv", format=FileFormat.CSV, sha256=sha,
                      status=status)


def test_same_document_cannot_be_imported_twice(app):
    with app.db.session() as s:
        s.add(ImportBatch(mode=ImportMode.MONTHLY, files=[
            _file(status=ImportFileStatus.CANCELLED), _file(status=ImportFileStatus.IMPORTED)]))
    with pytest.raises(IntegrityError), app.db.session() as s:
        s.add(ImportBatch(mode=ImportMode.MONTHLY, files=[_file(status=ImportFileStatus.IMPORTED)]))


def test_interrupted_confirmation_leaves_nothing_half_done(app, account_id):
    with app.db.session() as s:
        batch = ImportBatch(mode=ImportMode.HISTORICAL, status=BatchStatus.REVIEW, files=[_file()])
        s.add(batch)
        s.flush()
        s.add_all(StagedTransaction(import_file_id=batch.files[0].id, row_number=n, raw={"n": n}, amount=Decimal(-n))
                  for n in (1, 2))
    with pytest.raises(RuntimeError), app.db.session() as s:
        for row in s.scalars(select(StagedTransaction)):
            row.decision = StagedDecision.IMPORT
            s.add(movement(account_id, str(row.amount)))
        s.get(ImportBatch, batch.id).status = BatchStatus.CONFIRMED
        s.flush()
        raise RuntimeError("cierre inesperado")
    with app.db.session() as s:
        assert s.get(ImportBatch, batch.id).status is BatchStatus.REVIEW
        assert s.scalars(select(StagedTransaction.decision)).all() == [StagedDecision.PENDING] * 2
    assert app.people.transaction_count() == 0


def test_movement_with_source_cannot_be_deleted(app, account_id):
    with app.db.session() as s:
        batch, tx = ImportBatch(mode=ImportMode.MONTHLY, files=[_file(), _file("b" * 64)]), movement(account_id)
        s.add_all([batch, tx])
        s.flush()
        s.add_all(TransactionSource(transaction_id=tx.id, import_file_id=f.id, row_number=1, raw_text="CAFE")
                  for f in batch.files)  # el mismo movimiento en dos extractos solapados
    with pytest.raises(IntegrityError), app.db.session() as s:
        s.delete(s.get(Transaction, tx.id))


def test_transfer_rules(app, account_id):
    with app.db.session() as s:
        a, b, c = (movement(account_id, v, type=TransactionType.TRANSFER) for v in ("-5", "5", "5"))
        s.add_all([a, b, c])
        s.flush()
        s.add(Transfer(kind=LinkKind.INTERNAL, status=LinkStatus.CONFIRMED, out_transaction_id=a.id,
                       in_transaction_id=b.id))
        s.add(Transfer(kind=LinkKind.INTERNAL, status=LinkStatus.PROPOSED, out_transaction_id=a.id,
                       in_transaction_id=c.id))
    for bad in (dict(out_transaction_id=a.id, in_transaction_id=c.id, status=LinkStatus.CONFIRMED),
                dict(out_transaction_id=c.id, in_transaction_id=c.id), dict(out_transaction_id=c.id)):
        with pytest.raises(IntegrityError), app.db.session() as s:
            s.execute(text("DELETE FROM transfers WHERE status = 'proposed'"))
            s.add(Transfer(kind=LinkKind.INTERNAL, **bad))


def test_scheduled_payment_is_paid_only_with_a_movement(app):
    with pytest.raises(IntegrityError), app.db.session() as s:
        s.add(ScheduledPayment(concept="Alquiler", due_date=date(2026, 1, 1), expected_amount=Decimal(1000),
                               currency="EUR", status=PaymentStatus.PAID))


def test_audit_records_changes(app, account_id):
    with app.db.session() as s:
        s.add(movement(account_id))
    with app.db.session() as s:
        s.scalar(select(Transaction)).amount = Decimal("-20")
    with app.db.session() as s:
        rows = s.scalars(select(AuditLog).where(AuditLog.entity == "transactions")).all()
        assert [(r.action, r.changes) for r in rows] == [(AuditAction.UPDATE, {"amount": ["-12.3400", "-20"]})]


def test_audit_covers_holders_shares_and_hides_iban(app, account_id):
    luis = app.people.save_user("Luis")
    app.people.save_account(name="Nómina", type="checking", currency="EUR", holder_ids=[1, luis], bank="Banco Uno",
                            iban="ES9121000418450200051332", account_id=account_id)
    with app.db.session() as s:
        s.add(movement(account_id, shares=[TransactionShare(user_id=luis, percent=Decimal("33.33"))]))
    with app.db.session() as s:
        change = s.scalars(select(AuditLog.changes).where(AuditLog.entity == "accounts",
                                                          AuditLog.action == AuditAction.UPDATE)).one()
        assert change == {"holders": [[1], [1, luis]], "iban_hash": [None, "***"], "iban_last4": [None, "1332"]}
        assert s.scalars(select(AuditLog.changes).where(AuditLog.entity == "transaction_shares")).one()["percent"] == [
            None, "33.33"]


def test_audit_is_rolled_back_with_its_change(app):
    with pytest.raises(RuntimeError), app.db.session() as s:
        s.add(User(name="Nadie"))
        s.flush()
        raise RuntimeError
    with app.db.session() as s:
        assert not s.scalars(select(AuditLog).where(AuditLog.entity == "users")).all()


@pytest.mark.parametrize("sql", ["DELETE FROM audit_log", "UPDATE audit_log SET entity = 'x'"])
def test_audit_is_append_only(app, account_id, sql):
    with pytest.raises(IntegrityError, match="append-only"), app.db.session() as s:
        s.execute(text(sql))


def test_foreign_keys_and_no_amounts_in_errors(app, account_id):
    with pytest.raises(IntegrityError) as e, app.db.session() as s:
        s.add(movement(999, "-98765.43", original_concept="SECRETO"))
    assert "98765" not in str(e.value) and "SECRETO" not in str(e.value)


def test_database_is_wal(app):
    with closing(sqlite3.connect(app.paths.database)) as c:
        assert c.execute("PRAGMA journal_mode").fetchone()[0] == "wal"
