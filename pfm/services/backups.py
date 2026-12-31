"""Copias de seguridad de la base de datos: crear, comprobar, listar y restaurar."""
import logging
import os
import re
import shutil
import sqlite3
from contextlib import closing
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from ..core.errors import AppError
from ..core.paths import DataPaths
from ..db.migrate import file_revision, known_revisions

log = logging.getLogger(__name__)

AUTO, MANUAL, MIGRATION, RESTORE, IMPORT = "auto", "manual", "migration", "restore", "import"
_NAME = re.compile(r"finance-(\d{8}-\d{6})-(auto|manual|migration|restore|import)(?:-\d+)?\.sqlite")


@dataclass(frozen=True)
class BackupInfo:
    path: Path
    created_at: datetime  # hora local
    reason: str
    size: int


def check_database(path: Path) -> str | None:
    """Lee el archivo entero en busca de daños. Devuelve la versión del esquema (None si está vacío)."""
    try:
        revision = file_revision(path)
        with closing(sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro", uri=True)) as c:
            if c.execute("PRAGMA integrity_check").fetchone()[0] != "ok" or \
                    c.execute("PRAGMA foreign_key_check").fetchone():
                raise AppError("error.db_damaged")
    except sqlite3.OperationalError as e:
        raise AppError("error.db_unavailable") from e  # bloqueada o sin permiso: no significa que esté dañada
    except sqlite3.DatabaseError as e:
        raise AppError("error.db_damaged") from e
    if revision is not None and revision not in known_revisions():
        raise AppError("error.db_newer")
    return revision


def _copy(source: Path, target: Path) -> None:
    """Copia coherente aunque la base esté en uso, comprobada antes de darle su nombre definitivo."""
    partial = target.with_name(target.name + ".partial")
    partial.unlink(missing_ok=True)
    try:
        with closing(sqlite3.connect(source)) as src, closing(sqlite3.connect(partial)) as dst:
            src.backup(dst)
            dst.execute("PRAGMA journal_mode = DELETE")  # un único archivo, sin -wal
        if check_database(partial) is None:
            raise AppError("error.backup_invalid")
        os.replace(partial, target)
    finally:
        partial.unlink(missing_ok=True)


class BackupService:
    def __init__(self, paths: DataPaths):
        self._paths = paths

    def create(self, reason: str = MANUAL) -> Path:
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        target, n = self._paths.backups / f"finance-{stamp}-{reason}.sqlite", 1
        while target.exists():
            n += 1
            target = self._paths.backups / f"finance-{stamp}-{reason}-{n}.sqlite"
        _copy(self._paths.database, target)
        log.info("Copia creada: %s", target.name)
        return target

    def export(self, target: Path) -> None:
        """Copia en otro lugar, por ejemplo un disco externo."""
        if target.resolve() == self._paths.database.resolve():
            raise AppError("error.backup_same_file")
        _copy(self._paths.database, target)

    def list(self) -> list[BackupInfo]:
        """De la más reciente a la más antigua."""
        found = []
        for path in self._paths.backups.glob("finance-*.sqlite"):
            if match := _NAME.fullmatch(path.name):
                found.append(BackupInfo(path, datetime.strptime(match[1], "%Y%m%d-%H%M%S"), match[2],
                                        path.stat().st_size))
        return sorted(found, key=lambda b: (b.created_at, b.path.name), reverse=True)

    def daily(self, keep: int) -> None:
        """Una copia automática al día. Solo se retiran automáticas antiguas, nunca las demás."""
        automatic = [b for b in self.list() if b.reason == AUTO]
        if not automatic or automatic[0].created_at.date() != datetime.now().date():
            self.create(AUTO)
            automatic = [b for b in self.list() if b.reason == AUTO]
        for old in automatic[keep:]:
            old.path.unlink()
            log.info("Copia automática antigua retirada: %s", old.path.name)

    def restore(self, backup: Path) -> Path | None:
        """Sustituye la base por la copia. La base debe estar cerrada. Devuelve dónde queda la anterior."""
        if backup.resolve() == self._paths.database.resolve():
            raise AppError("error.backup_same_file")
        try:
            valid = check_database(backup) is not None
        except AppError as e:
            if e.key == "error.db_newer":
                raise
            valid = False
        if not valid:
            raise AppError("error.backup_invalid")
        database = self._paths.database
        incoming = database.with_name("incoming.partial")
        try:
            shutil.copyfile(backup, incoming)
            check_database(incoming)
            previous = self._set_aside(database)
            os.replace(incoming, database)
        finally:
            incoming.unlink(missing_ok=True)
        log.info("Base restaurada desde %s", backup.name)
        return previous

    def _set_aside(self, database: Path) -> Path | None:
        """Conserva la base actual: como copia normal si está sana, o tal cual si está dañada."""
        if not database.exists():
            return None
        extras = [database.with_name(database.name + suffix) for suffix in ("-wal", "-shm")]
        try:
            previous = self.create(RESTORE)
        except (AppError, sqlite3.DatabaseError):
            stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
            previous = self._paths.backups / f"damaged-{stamp}.sqlite"
            shutil.copyfile(database, previous)
            for extra in extras:
                if extra.exists():
                    shutil.copyfile(extra, previous.with_name(previous.name + extra.name[-4:]))
        # Un -wal de la base anterior junto a la restaurada la estropearía.
        for extra in extras:
            extra.unlink(missing_ok=True)
        return previous
