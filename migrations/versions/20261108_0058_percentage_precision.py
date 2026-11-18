"""Match percentage precision to the supported hosting and stock limits.

Revision ID: 20261108_0058
Revises: 20261108_0057
"""
import sqlalchemy as sa
from alembic import op

revision = "20261108_0058"
down_revision = "20261108_0057"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("plans") as batch:
        batch.alter_column("hospedagem_percentual", existing_type=sa.Numeric(5, 2), type_=sa.Numeric(6, 2), existing_nullable=False)
    with op.batch_alter_table("pecas") as batch:
        batch.alter_column("margem", existing_type=sa.Numeric(5, 2), type_=sa.Numeric(7, 2), existing_nullable=True)


def downgrade():
    connection = op.get_bind()
    for table, column in (("plans", "hospedagem_percentual"), ("pecas", "margem")):
        if connection.execute(sa.text(f"SELECT COUNT(*) FROM {table} WHERE {column} > 999.99")).scalar_one():
            raise RuntimeError("Downgrade recusado: há percentuais que seriam truncados.")
    with op.batch_alter_table("pecas") as batch:
        batch.alter_column("margem", existing_type=sa.Numeric(7, 2), type_=sa.Numeric(5, 2), existing_nullable=True)
    with op.batch_alter_table("plans") as batch:
        batch.alter_column("hospedagem_percentual", existing_type=sa.Numeric(6, 2), type_=sa.Numeric(5, 2), existing_nullable=False)
