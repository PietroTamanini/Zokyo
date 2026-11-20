"""Store each user's guided dashboard tour preferences."""
import sqlalchemy as sa
from alembic import op

revision = "20261120_0069"
down_revision = "20261118_0068"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "usuarios",
        sa.Column("dashboard_tour_seen", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.add_column(
        "usuarios",
        sa.Column("dashboard_tour_auto", sa.Boolean(), nullable=False, server_default=sa.false()),
    )


def downgrade():
    op.drop_column("usuarios", "dashboard_tour_auto")
    op.drop_column("usuarios", "dashboard_tour_seen")
