"""Copias, restauración, migraciones y arranque con la base en mal estado."""
import shutil
import sqlite3
import subprocess
import sys
from contextlib import closing
from datetime import datetime, timedelta
from pathlib import Path

import pytest
from sqlalchemy import text

from pfm.core.errors import AppError
from pfm.db import migrate
from pfm.db.engine import Database
from pfm.db.models import User
from pfm.services.app import App

NEXT = '''
import sqlalchemy as sa
from alembic import op
revision, down_revision, branch_labels, depends_on = "9999", "%s", None, None
def upgrade():
    with op.batch_alter_table("accounts") as b:
        b.add_column(sa.Column("extra", sa.Integer()))
    %s
'''


def names(app):
    return [u.name for u in app.people.users()]


def reasons(app):
    return [b.reason for b in app.backups.list()]


def fails(key, call, *args):
    with pytest.raises(AppError) as e:
        call(*args)
    assert e.value.key == key


def test_backup_and_restore(app):
    app.people.save_user("Ana")
    backup = app.backups.create()
    app.people.save_user("Luis")
    previous = app.restore(backup)
    assert names(app) == ["Ana"]
    app.restore(previous)  # lo sustituido se puede recuperar
    assert names(app) == ["Ana", "Luis"]


def test_backup_of_open_database_is_a_single_complete_file(app, tmp_path):
    app.people.save_user("Ana")  # aún en el -wal
    target = tmp_path / "externo.sqlite"
    app.backups.export(target)
    assert [p.name for p in tmp_path.glob("externo*")] == ["externo.sqlite"]
    with closing(sqlite3.connect(target)) as c:
        assert c.execute("SELECT name FROM users").fetchall() == [("Ana",)]


def test_invalid_backup_changes_nothing(app, tmp_path):
    app.people.save_user("Ana")
    junk, foreign, empty = (tmp_path / n for n in ("junk", "foreign", "empty"))
    junk.write_bytes(b"esto no es una base de datos" * 100)
    empty.write_bytes(b"")
    with closing(sqlite3.connect(foreign)) as c:
        c.execute("CREATE TABLE x (y)")
    for bad in (junk, foreign, empty, tmp_path / "no existe"):
        fails("error.backup_invalid", app.restore, bad)
        assert names(app) == ["Ana"]
    fails("error.backup_same_file", app.restore, app.paths.database)
    fails("error.backup_same_file", app.backups.export, app.paths.database)
    assert names(app) == ["Ana"] and "restore" not in reasons(app)


def test_daily_backup_and_rotation(app):
    manual = app.backups.create()
    for days in range(1, 9):
        stamp = (datetime.now() - timedelta(days=days)).strftime("%Y%m%d-%H%M%S")
        shutil.copyfile(manual, app.paths.backups / f"finance-{stamp}-auto.sqlite")
    app.settings.set("backup_keep", 5)
    app.close(), app.open()
    app.close(), app.open()  # el mismo día no hace otra
    assert sorted(reasons(app)) == ["auto"] * 5 + ["manual"]
    assert app.backups.list()[0].created_at.date() == datetime.now().date()


def test_damaged_database_is_kept_and_can_be_replaced(app):
    app.people.save_user("Ana")
    backup = app.backups.create()
    app.close()
    damaged = b"SQLite format 3\0" + b"\xff" * 8000
    app.paths.database.write_bytes(damaged)
    fails("error.db_damaged", app.open)
    assert app.paths.database.read_bytes() == damaged  # abrir no la toca
    previous = app.restore(backup)
    assert names(app) == ["Ana"] and previous.read_bytes() == damaged


def test_newer_database_is_not_touched(app):
    with app.db.session() as s:
        s.execute(text("UPDATE alembic_version SET version_num = 'futura'"))
    app.close()
    before = app.paths.database.read_bytes()
    fails("error.db_newer", app.open)
    assert app.paths.database.read_bytes() == before


@pytest.fixture
def next_migration(tmp_path, monkeypatch):
    """Simula una versión futura del programa con una migración más."""
    def use(extra=""):
        folder = tmp_path / "migrations"
        shutil.copytree(migrate.FOLDER, folder, ignore=shutil.ignore_patterns("__pycache__"))
        (folder / "versions" / "9999_next.py").write_text(NEXT % (migrate.head_revision(), extra or "pass"))
        monkeypatch.setattr(migrate, "FOLDER", folder)
    return use


def test_migration_keeps_data_and_makes_a_backup(app, account_id, next_migration):
    app.close()
    next_migration()
    app.open()
    account = app.people.accounts()[0]
    # Rehacer `accounts` no arrastra las filas que dependen de ella.
    assert account.name == "Nómina" and [h.name for h in account.holders] == ["Ana"]
    assert "migration" in reasons(app)
    with app.db.session() as s:
        assert s.execute(text("SELECT version_num FROM alembic_version")).scalar() == "9999"
        assert s.execute(text("PRAGMA foreign_keys")).scalar() == 1


@pytest.mark.parametrize("failure", ["raise RuntimeError('fallo')", "op.execute('DELETE FROM users')"])
def test_failed_migration_leaves_everything_as_it_was(app, account_id, next_migration, monkeypatch, failure):
    original = migrate.FOLDER
    app.close()
    next_migration(failure)
    with pytest.raises((RuntimeError, AppError)):
        app.open()
    monkeypatch.setattr(migrate, "FOLDER", original)
    app.open()  # la versión anterior del programa la sigue abriendo
    assert names(app) == ["Ana"] and app.people.accounts()[0].name == "Nómina"
    with app.db.session() as s:
        assert "extra" not in [r[1] for r in s.execute(text("PRAGMA table_info(accounts)"))]


CRASH = """
import os, sys
from pathlib import Path
from pfm.core.paths import DataPaths
from pfm.db.models import User
from pfm.services.app import App
app = App(DataPaths(Path(sys.argv[1])))
app.open()
app.people.save_user("Confirmado")
with app.db.session() as s:
    s.add(User(name="A medias"))
    s.flush()
    os._exit(1)
"""


def test_process_killed_mid_transaction(tmp_path):
    root = Path(__file__).parent.parent
    folder = tmp_path / "datos"
    result = subprocess.run([sys.executable, "-c", CRASH, str(folder)], cwd=root, capture_output=True, text=True)
    assert result.returncode == 1 and not result.stderr
    from pfm.core.paths import DataPaths
    app = App(DataPaths(folder))
    app.open()
    try:
        assert names(app) == ["Confirmado"]
    finally:
        app.close()


def test_interrupted_first_start(app):
    """Un archivo vacío, creado justo antes de un corte, no impide empezar."""
    app.close()
    app.paths.database.write_bytes(b"")
    app.open()
    assert len(app.categories.tree("es")) == 8


def test_failed_automatic_backup_does_not_block_start(app, monkeypatch):
    app.close()
    monkeypatch.setattr(app.backups, "create", lambda reason: (_ for _ in ()).throw(OSError("disco lleno")))
    app.open()
    assert app.backup_failed


def test_phase_1_database_is_updated(app, account_id):
    """Una base creada con la primera versión del esquema se abre con sus datos y con copia previa."""
    app.close()
    app.paths.database.unlink()
    db = Database(app.paths.database)
    migrate.upgrade(db.engine, "0001")
    with db.session() as s:
        s.add(User(name="De antes"))
    db.close()
    app.open()
    assert names(app) == ["De antes"] and "migration" in reasons(app)
    assert app.imports.open_batch() is None
