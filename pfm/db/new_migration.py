"""Para desarrollo: crea una migración con las diferencias entre los modelos y el esquema actual.

    python -m pfm.db.new_migration 0002 "descripcion"

Hay que revisar a mano el archivo generado antes de usarlo.
"""
import sys
import tempfile
from pathlib import Path

from alembic import command

from .engine import make_engine
from .migrate import config, head_revision, upgrade


def main(revision: str, message: str) -> None:
    with tempfile.TemporaryDirectory() as folder:
        engine = make_engine(Path(folder) / "schema.sqlite")
        try:
            if head_revision():
                upgrade(engine)
            with engine.connect() as connection:
                cfg = config()
                cfg.attributes["connection"] = connection
                command.revision(cfg, message, rev_id=revision, autogenerate=True)
        finally:
            engine.dispose()


if __name__ == "__main__":
    main(*sys.argv[1:3])
