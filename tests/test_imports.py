"""Importaciones completas contra la base de datos, con extractos inventados."""
import re
from datetime import date, timedelta
from decimal import Decimal as D

import pytest
from sqlalchemy import func, select
from test_importing import HEADER, IBAN, xlsx

from pfm.core.enums import CardType, DuplicateStatus, ImportMode, Ownership, StagedDecision, TransactionType
from pfm.core.errors import AppError
from pfm.db.models import AuditLog, BankProfile, StagedTransaction, Transaction, TransactionSource


def fails(key, call, *args):
    with pytest.raises(AppError) as e:
        call(*args)
    assert e.value.key == key


@pytest.fixture
def bank(app, tmp_path):
    return Bank(app, tmp_path)


class Bank:
    """Una cuenta y una tarjeta, y atajos para generar e importar extractos."""

    def __init__(self, app, folder):
        self.app, self.folder, self.n = app, folder, 0
        self.ana = app.people.save_user("Ana")
        self.account = app.people.save_account(name="Nómina", type="checking", currency="EUR", holder_ids=[self.ana],
                                               bank="Uno", iban=IBAN)
        self.card = app.people.save_card(name="Visa", type=CardType.CREDIT, account_id=self.account,
                                         holder_id=self.ana, last4="1234")
        # Un movimiento al día de enero a abril, con saldo coherente.
        balance, self.year = D(5000), []
        for n in range(120):
            amount = D(1500) if n % 30 == 0 else D("-3.50")
            balance += amount
            self.year.append([date(2026, 1, 1) + timedelta(days=n), None, "NOMINA" if amount > 0 else "CAFE SOL",
                              float(amount), float(balance)])

    def file(self, rows, header=HEADER, iban=IBAN):
        self.n += 1
        return xlsx(self.folder / f"extracto{self.n}.xlsx", [["Cuenta", iban], header, *rows])

    def months(self, first, last):
        return self.file([r for r in self.year if first <= r[0].month <= last])

    def start(self, *paths, account=None, card=None):
        drafts, errors = self.app.statements.prepare(list(paths))
        assert not errors
        for d in drafts:
            d.account_id, d.card_id = account or d.account_id or self.account, card or d.card_id
        return self.app.imports.start(drafts)

    def load(self, *paths, **owner):
        batch = self.start(*paths, **owner)
        return self.app.imports.confirm(batch)

    def stored(self):
        return self.app.movements.search()


def test_historical_import_with_overlapping_statements(bank):
    batch = bank.start(bank.months(1, 3), bank.months(2, 4), bank.months(4, 4))
    assert bank.app.imports.open_batch().mode is ImportMode.HISTORICAL
    summary = bank.app.imports.summary(batch)
    assert (summary["files"], summary["found"], summary["to_import"], summary["pending"]) == (3, 209, 120, 0)
    assert (summary["incomes"], summary["expenses"], summary["duplicates"]) == (4, 116, 89)
    assert bank.app.people.transaction_count() == 0  # nada definitivo antes de confirmar
    bank.app.imports.confirm(batch)
    assert sorted((t.operation_date, t.amount) for t in bank.stored()) == [(r[0], D(str(r[3]))) for r in bank.year]
    with bank.app.db.session() as s:
        assert s.scalar(select(func.count()).select_from(TransactionSource)) == 209  # cada aparición queda anotada


def test_same_statement_twice(bank):
    path = bank.months(1, 1)
    bank.load(path)
    drafts, errors = bank.app.statements.prepare([path])
    assert not drafts and errors[0][1].key == "error.file_imported"
    # Los mismos movimientos descargados otra vez, en un archivo distinto.
    again = bank.file([*bank.year[:31], []], [*HEADER, "Notas"])
    assert bank.load(again)["to_import"] == 0 and len(bank.stored()) == 31


def test_same_file_selected_twice(bank):
    path = bank.months(1, 1)
    drafts, errors = bank.app.statements.prepare([path, path])
    assert len(drafts) == 1 and errors[0][1].key == "error.file_repeated"


def test_monthly_import_only_adds_the_new_and_asks_nothing(bank):
    bank.load(bank.months(1, 2))
    before = {t.id: (t.updated_at, t.amount) for t in bank.stored()}
    drafts, _ = bank.app.statements.prepare([bank.months(2, 3)])
    assert not drafts[0].needs_setup  # cuenta reconocida por el IBAN y formato recordado
    batch = bank.app.imports.start(drafts)
    assert bank.app.imports.open_batch().mode is ImportMode.MONTHLY
    assert bank.app.imports.confirm(batch)["to_import"] == 31
    assert len(bank.stored()) == 90
    assert {t.id: (t.updated_at, t.amount) for t in bank.stored() if t.id in before} == before


def test_month_after_month_without_overlap(bank):
    for month in (1, 3, 2, 4):
        batch = bank.start(bank.months(month, month))
        summary = bank.app.imports.summary(batch)
        if month != 3:  # marzo llega sin febrero: aún no se sabe si continúa
            assert summary["pending"] == 0
        bank.app.imports.decide([r.id for r in bank.app.imports.rows(batch)], StagedDecision.IMPORT)
        bank.app.imports.confirm(batch)
    assert len(bank.stored()) == 120


def test_without_iban_the_account_is_only_proposed(bank):
    bank.load(bank.file([r[:4] for r in bank.year[:20]], HEADER[:4], iban="-"))
    draft = bank.app.statements.prepare([bank.file([r[:4] for r in bank.year[20:40]], HEADER[:4], iban="-")])[0][0]
    assert draft.account_id == bank.account and draft.needs_setup


def test_edge_days_without_balance_wait_for_the_user(bank):
    short = [r[:4] for r in bank.year]
    bank.load(bank.file(short[:20], HEADER[:4]))
    batch = bank.start(bank.file(short[10:30], HEADER[:4]))
    imports = bank.app.imports
    doubtful = [r for r in imports.rows(batch) if r.decision == StagedDecision.PENDING]
    # El primer día del nuevo y el último del anterior.
    assert {r.operation_date for r in doubtful} == {short[10][0], short[19][0]}
    assert all(imports.counterpart(r).operation_date == r.operation_date for r in doubtful)
    fails("error.import_pending", imports.confirm, batch)
    imports.decide([r.id for r in doubtful], StagedDecision.SKIP)
    imports.confirm(batch)
    assert len(bank.stored()) == 30


def test_several_banks_and_card_at_once(bank):
    other = bank.app.people.save_account(name="Otra", type="checking", currency="EUR", holder_ids=[bank.ana], bank="Dos")
    rows = [r[:4] for r in bank.year[1:10]]
    drafts, _ = bank.app.statements.prepare([
        bank.months(1, 1), bank.file(rows, ["Date", "Value date", "Description", "Amount"], iban="-"),
        xlsx(bank.folder / "visa.xlsx", [["Tarjeta ****1234"], ["Fecha", "Comercio", "Importe"],
                                         *[[r[0], r[2], 3.5] for r in rows]])])
    drafts[1].account_id = other
    card = drafts[2]
    assert (card.account_id, card.card_id) == (bank.account, bank.card) and bank.app.statements.suggests_invert(card)
    card.layout = type(card.layout)(card.layout.header_row, card.layout.columns, invert=True)
    batch = bank.app.imports.start(drafts)
    # Los mismos importes y conceptos en cuentas distintas no son duplicados.
    assert bank.app.imports.confirm(batch)["to_import"] == 31 + 9 + 9
    cards = [t for t in bank.stored() if t.card_id]
    assert len(cards) == 9 and all(t.amount == D("-3.5") and t.user_id == bank.ana for t in cards)


def test_joint_account(bank):
    luis = bank.app.people.save_user("Luis")
    joint = bank.app.people.save_account(name="Común", type="checking", currency="EUR", holder_ids=[bank.ana, luis],
                                         bank="Dos")
    bank.load(bank.file(bank.year[:3], iban="-"), account=joint)
    assert {(t.ownership, t.user_id) for t in bank.stored()} == {(Ownership.JOINT, None)}


def test_problem_rows_must_be_fixed_or_excluded(bank):
    d = date(2026, 1, 2)
    batch = bank.start(bank.file([[d, None, "A", -1, None], ["32/01/2026", None, "B", -2, None],
                                  [d, None, "C", "¿?", None], [None, None, "TOTAL", -3, None]]))
    imports = bank.app.imports
    a, b, c, total = imports.rows(batch)
    assert [r.decision for r in (a, b, c, total)] == ["import", "pending", "pending", "pending"]
    fails("error.row_incomplete", imports.decide, [b.id], StagedDecision.IMPORT)
    imports.edit(b.id, "operation_date", date(2026, 1, 3))
    imports.edit(c.id, "amount", D("4.50"))
    fails("error.amount_invalid", imports.edit, c.id, "amount", D("4.505"))
    imports.decide([total.id], StagedDecision.SKIP)
    imports.confirm(batch)
    assert {(t.original_concept, t.amount, t.type) for t in bank.stored()} == {
        ("A", -1, TransactionType.EXPENSE), ("B", -2, TransactionType.EXPENSE), ("C", D("4.5"), TransactionType.INCOME)}


def test_corrected_row_is_recognised_when_it_comes_again(bank):
    rows = [r[:4] for r in bank.year[:20]]
    batch = bank.start(bank.file(rows, HEADER[:4]))
    row = bank.app.imports.rows(batch)[10]
    bank.app.imports.edit(row.id, "amount", D("-99"))
    bank.app.imports.edit(row.id, "concept", "Corregido")
    bank.app.imports.edit(row.id, "operation_date", date(2025, 6, 1))
    bank.app.imports.confirm(batch)
    batch = bank.start(bank.file([[date(2025, 12, 1), None, "X", -1], *rows, [date(2026, 3, 1), None, "Y", -1]], HEADER[:4]))
    again = [r for r in bank.app.imports.rows(batch) if r.fingerprint == row.fingerprint]
    assert again[0].duplicate_status != DuplicateStatus.NEW


def test_bank_changes_the_text(bank):
    rows = [r[:4] for r in bank.year[:20]]
    bank.load(bank.file(rows, HEADER[:4]))
    changed = [list(r) for r in rows]
    changed[5][2] = "COMPRA CAFE SOL MADRID"
    batch = bank.start(bank.file([[date(2025, 12, 1), None, "X", -1], *changed, [date(2026, 2, 9), None, "Y", -1]],
                                 HEADER[:4]))
    imports = bank.app.imports
    row = next(r for r in imports.rows(batch) if r.concept == changed[5][2])
    assert (row.duplicate_status, row.decision) == (DuplicateStatus.UPDATE, StagedDecision.PENDING)
    pending = [r.id for r in imports.rows(batch) if r.decision == StagedDecision.PENDING and r.id != row.id]
    if pending:
        imports.decide(pending, StagedDecision.SKIP)
    imports.decide([row.id], StagedDecision.UPDATE_EXISTING)
    imports.confirm(batch)
    assert len(bank.stored()) == 22 and changed[5][2] in {t.original_concept for t in bank.stored()}
    with bank.app.db.session() as s:
        assert s.scalar(select(func.count()).select_from(AuditLog).where(AuditLog.entity == "transactions")) == 1


def test_type_category_and_account(bank):
    batch = bank.start(bank.file(bank.year[:3]))
    imports, (salary, coffee, _) = bank.app.imports, bank.app.imports.rows(batch)
    fails("error.type_sign", imports.set_type, [salary.id, coffee.id], TransactionType.REFUND)
    imports.set_type([salary.id, coffee.id], TransactionType.TRANSFER)
    food = bank.app.categories.tree("es")[1].children[2]
    imports.set_category([coffee.id], food.id)
    other = bank.app.people.save_account(name="$", type="checking", currency="USD", holder_ids=[bank.ana], bank="Dos")
    imports.set_account([salary.id], other)
    assert "currency" in imports.rows(batch)[0].problems
    fails("error.import_pending", imports.confirm, batch)
    imports.edit(salary.id, "currency", "USD")
    imports.confirm(batch)
    by_id = {t.original_concept + str(t.operation_date.day): t for t in bank.stored()}
    assert by_id["NOMINA1"].account_id == other and by_id["NOMINA1"].type == TransactionType.TRANSFER
    assert by_id["CAFE SOL2"].category_id == food.id and by_id["CAFE SOL2"].classification_status == "user"


def test_interrupted_and_cancelled_import(bank):
    app, path = bank.app, bank.months(1, 1)
    batch = bank.start(path)
    app.close(), app.open()  # se cerró el programa
    assert app.imports.open_batch().id == batch and len(app.imports.rows(batch)) == 31
    fails("error.import_open", app.imports.start, app.statements.prepare([bank.months(2, 2)])[0])
    app.imports.cancel(batch)
    assert app.imports.open_batch() is None and app.people.transaction_count() == 0
    fails("error.not_found", app.imports.confirm, batch)
    bank.load(path)  # un documento cancelado se puede volver a importar
    assert len(bank.stored()) == 31


def test_failure_while_confirming_changes_nothing(bank, monkeypatch):
    batch = bank.start(bank.months(1, 1))
    monkeypatch.setattr(TransactionSource, "__init__", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("corte")))
    with pytest.raises(RuntimeError):
        bank.app.imports.confirm(batch)
    monkeypatch.undo()
    assert bank.app.people.transaction_count() == 0
    bank.app.imports.confirm(batch)
    assert len(bank.stored()) == 31


def test_import_can_be_undone_with_its_backup(bank):
    bank.load(bank.months(1, 1))
    backup = next(b for b in bank.app.backups.list() if b.reason == "import")
    bank.app.restore(backup.path)
    assert bank.app.people.transaction_count() == 0 and bank.app.imports.open_batch() is not None


def test_voided_movement_does_not_come_back(bank):
    rows = [r[:4] for r in bank.year[:20]]
    bank.load(bank.file(rows, HEADER[:4]))
    with bank.app.db.session() as s:
        tx = s.scalars(select(Transaction).where(Transaction.operation_date == rows[8][0])).one()
        tx.voided_at = tx.created_at
    batch = bank.start(bank.file([[date(2025, 12, 1), None, "X", -1], *rows], HEADER[:4]))
    row = next(r for r in bank.app.imports.rows(batch) if r.operation_date == rows[8][0])
    assert row.decision == StagedDecision.SKIP


def test_missing_row_is_reported(bank):
    summary = bank.app.imports.summary(bank.start(bank.file([*bank.year[:5], *bank.year[6:10]])))
    assert summary["balance_breaks"] == 1


def test_changed_format_creates_a_version(bank):
    bank.load(bank.file(bank.year[:5], iban="-"))
    drafts, _ = bank.app.statements.prepare([bank.file(bank.year[5:9], iban="-")])
    drafts[0].layout = type(drafts[0].layout)(drafts[0].layout.header_row, drafts[0].layout.columns, invert=True)
    bank.app.imports.confirm(bank.app.imports.start(drafts))
    with bank.app.db.session() as s:
        assert s.scalars(select(BankProfile.version).order_by(BankProfile.id)).all() == [1, 2]


def test_full_iban_of_the_document_is_not_stored(bank):
    bank.load(bank.months(1, 1))
    bank.app.close()
    assert not re.search(rb"9121000418450200051332|9121 0004|0418 4502", bank.app.paths.database.read_bytes())


def test_other_iban_is_noticed(bank):
    draft = bank.app.statements.prepare([bank.file(bank.year[:3], iban="GB82 WEST 1234 5698 7654 32")])[0][0]
    assert draft.account_id is None
    draft.account_id = bank.account
    assert bank.app.statements.other_iban(draft)


def test_search(bank):
    bank.load(bank.months(1, 1))
    movements = bank.app.movements
    assert movements.years() == [2026]
    assert len(movements.search(2026, bank.account, "nómina")) == 2 and not movements.search(2025)
    assert movements.search(text="%") == []
    assert movements.sources(bank.stored()[0].id) == [("extracto1.xlsx", "Sheet!33")]


def test_a_big_year(bank):
    rows = [[date(2025, 1, 1) + timedelta(days=n // 14), None, f"COMERCIO {n % 97}", -(n % 50) - 1.25] for n in range(3000)]
    batch = bank.start(bank.file(rows, HEADER[:4]))
    bank.app.imports.edit(bank.app.imports.rows(batch)[0].id, "concept", "Otro")
    bank.app.imports.confirm(batch)
    assert len(bank.stored()) == 3000
    assert bank.app.imports.summary(batch)["found"] == 3000
    with bank.app.db.session() as s:
        assert s.scalar(select(func.count()).select_from(StagedTransaction).where(
            StagedTransaction.transaction_id.is_(None))) == 0
