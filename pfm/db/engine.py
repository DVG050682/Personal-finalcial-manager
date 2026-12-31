"""Conexión con SQLite."""
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from sqlalchemy import Engine, create_engine, event
from sqlalchemy.orm import Session, sessionmaker

from . import audit  # noqa: F401  (activa el registro de cambios)


def make_engine(path: Path) -> Engine:
    # hide_parameters: que un error no escriba conceptos ni importes en los registros.
    engine = create_engine(f"sqlite:///{path.as_posix()}", connect_args={"timeout": 10}, hide_parameters=True)

    @event.listens_for(engine, "connect")
    def _configure(connection: sqlite3.Connection, _record) -> None:
        connection.isolation_level = None  # el BEGIN lo pone SQLAlchemy: así también son reversibles los CREATE/ALTER
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("PRAGMA journal_mode = WAL")
        connection.execute("PRAGMA synchronous = FULL")

    @event.listens_for(engine, "begin")
    def _begin(connection) -> None:
        connection.exec_driver_sql("BEGIN")

    return engine


class Database:
    def __init__(self, path: Path):
        self.path = path
        self.engine = make_engine(path)
        self._sessions = sessionmaker(self.engine, expire_on_commit=False)

    @contextmanager
    def session(self) -> Iterator[Session]:
        """Una unidad de trabajo: se guarda entera al salir o, si hay un error, no se guarda nada."""
        with self._sessions.begin() as session:
            yield session

    def close(self) -> None:
        self.engine.dispose()
