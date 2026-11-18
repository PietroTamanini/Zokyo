"""Reserve OS numbers atomically per organization."""
import sqlalchemy as sa
from alembic import op

revision = "20261117_0067"
down_revision = "20261116_0066"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "organizations",
        sa.Column("next_os_number", sa.Integer(), nullable=False, server_default="1"),
    )
    op.execute(sa.text(
        "UPDATE organizations SET next_os_number = ("
        "SELECT CASE WHEN COALESCE(MAX(numero), 0) > 0 THEN MAX(numero) + 1 "
        "ELSE COALESCE(MAX(id), 0) + 1 END FROM ordens_servico "
        "WHERE organization_id = organizations.id)"
    ))


def downgrade():
    op.drop_column("organizations", "next_os_number")
