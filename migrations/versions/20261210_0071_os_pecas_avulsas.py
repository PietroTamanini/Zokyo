"""Add parts used only by a single service order."""

import sqlalchemy as sa
from alembic import op

revision = "20261210_0071"
down_revision = "20261129_0070"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "os_pecas_avulsas",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("os_id", sa.Integer(), sa.ForeignKey("ordens_servico.id", ondelete="CASCADE"), nullable=False),
        sa.Column("nome", sa.String(length=200), nullable=False),
        sa.Column("quantidade", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("valor_unitario", sa.Numeric(10, 2), nullable=False, server_default="0"),
        sa.Column("link_compra", sa.String(length=1000), nullable=True),
        sa.Column("criado_em", sa.DateTime(), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_os_pecas_avulsas_os_id", "os_pecas_avulsas", ["os_id"])


def downgrade():
    op.drop_index("ix_os_pecas_avulsas_os_id", table_name="os_pecas_avulsas")
    op.drop_table("os_pecas_avulsas")
