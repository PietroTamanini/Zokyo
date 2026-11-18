"""Optional structured stock addresses; preserve legacy free-text locations."""
import sqlalchemy as sa
from alembic import op

revision = "20261114_0062"
down_revision = "20261114_0061"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("pecas") as batch:
        for name in ("corredor", "prateleira", "posicao"):
            batch.add_column(sa.Column(name, sa.String(50), nullable=True))
        batch.create_index("ix_pecas_org_localizacao", ["organization_id", "corredor", "prateleira", "posicao"])


def downgrade():
    if op.get_bind().execute(sa.text(
        "SELECT COUNT(*) FROM pecas WHERE corredor IS NOT NULL OR prateleira IS NOT NULL OR posicao IS NOT NULL"
    )).scalar():
        raise RuntimeError("Downgrade recusado: preserve os endereços físicos das peças em backup.")
    with op.batch_alter_table("pecas") as batch:
        batch.drop_index("ix_pecas_org_localizacao")
        for name in ("posicao", "prateleira", "corredor"):
            batch.drop_column(name)
