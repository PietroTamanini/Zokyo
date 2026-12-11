"""Store cost and margin snapshots for OS-only parts.

Revision ID: 20261211_0072
Revises: 20261210_0071
"""
from alembic import op
import sqlalchemy as sa


revision = "20261211_0072"
down_revision = "20261210_0071"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("os_pecas_avulsas") as batch:
        batch.add_column(sa.Column("custo_unitario", sa.Numeric(10, 2), nullable=False, server_default="0"))
        batch.add_column(sa.Column("margem_percentual", sa.Numeric(7, 2), nullable=False, server_default="0"))


def downgrade():
    with op.batch_alter_table("os_pecas_avulsas") as batch:
        batch.drop_column("margem_percentual")
        batch.drop_column("custo_unitario")
