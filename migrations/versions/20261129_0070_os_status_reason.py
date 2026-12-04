"""Registra a justificativa de transições de status."""

import sqlalchemy as sa
from alembic import op

revision = "20261129_0070"
down_revision = "20261120_0069"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("os_historico", sa.Column("justificativa", sa.String(500), nullable=True))


def downgrade():
    op.drop_column("os_historico", "justificativa")
