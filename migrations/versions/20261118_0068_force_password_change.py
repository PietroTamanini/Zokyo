"""Require temporary passwords to be changed on first login."""
import sqlalchemy as sa
from alembic import op

revision = "20261118_0068"
down_revision = "20261117_0067"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "usuarios",
        sa.Column("must_change_password", sa.Boolean(), nullable=False, server_default=sa.false()),
    )


def downgrade():
    op.drop_column("usuarios", "must_change_password")
