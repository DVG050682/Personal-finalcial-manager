"""Revisión de importaciones: avisos por documento y filas decididas por el usuario.

Revision ID: 0002
Revises: 0001
"""
import sqlalchemy as sa
from alembic import op

revision = '0002'
down_revision = '0001'
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table('import_files', schema=None) as batch_op:
        batch_op.add_column(sa.Column('warnings', sa.JSON(), nullable=True))

    with op.batch_alter_table('staged_transactions', schema=None) as batch_op:
        batch_op.add_column(sa.Column('decided_by_user', sa.Boolean(), server_default=sa.text('0'), nullable=False))


def downgrade() -> None:
    raise NotImplementedError("Para volver atrás, restaurar la copia previa a la migración")
