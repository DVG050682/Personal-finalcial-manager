"""Entorno de Alembic. La conexión la aporta `pfm.db.migrate`."""
from alembic import context

from pfm.db.models import Base
from pfm.db.types import ScaledDecimal, UtcDateTime


def render_item(kind, item, _autogen_context):
    """Las migraciones usan tipos estándar: así no dependen de clases que pueden cambiar con los años."""
    if kind == "type" and isinstance(item, ScaledDecimal):
        return "sa.BigInteger()"
    if kind == "type" and isinstance(item, UtcDateTime):
        return "sa.DateTime()"
    return False


context.configure(connection=context.config.attributes["connection"], target_metadata=Base.metadata,
                  render_as_batch=True, compare_type=True, render_item=render_item)
with context.begin_transaction():
    context.run_migrations()
