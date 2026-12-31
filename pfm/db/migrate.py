"""Aplicación de migraciones Alembic desde el propio programa."""
import sqlite3
from pathlib import Path

from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import Engine

from ..core.errors import AppError

FOLDER = Path(__file__).parent / "migrations"


def config() -> Config:
    cfg = Config()
    cfg.set_main_option("script_location", FOLDER.as_posix().replace("%", "%%"))
    return cfg


def head_revision() -> str:
    return ScriptDirectory.from_config(config()).get_current_head()


def known_revisions() -> set[str]:
    return {s.revision for s in ScriptDirectory.from_config(config()).walk_revisions()}


def file_revision(path: Path) -> str | None:
    """Versión del esquema de un archivo, sin modificarlo. None si aún no tiene tablas."""
    connection = sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro", uri=True)
    try:
        if not connection.execute("SELECT count(*) FROM sqlite_master").fetchone()[0]:
            return None
        if not connection.execute("SELECT 1 FROM sqlite_master WHERE name = 'alembic_version'").fetchone():
            raise AppError("error.db_foreign")
        row = connection.execute("SELECT version_num FROM alembic_version").fetchone()
        return row[0] if row else None
    finally:
        connection.close()


def upgrade(engine: Engine, revision: str = "head") -> None:
    """Todo o nada: si algo falla, el esquema y los datos quedan como estaban."""
    with engine.connect() as connection:
        raw = connection.connection.driver_connection
        # Alembic rehace tablas para modificarlas; con las claves activas, borrar la antigua arrastraría sus filas hijas.
        # Este PRAGMA no tiene efecto dentro de una transacción, por eso va antes.
        raw.execute("PRAGMA foreign_keys = OFF")
        try:
            with connection.begin():
                cfg = config()
                cfg.attributes["connection"] = connection
                command.upgrade(cfg, revision)
                if connection.exec_driver_sql("PRAGMA foreign_key_check").first():
                    raise AppError("error.db_integrity")
        finally:
            raw.execute("PRAGMA foreign_keys = ON")
