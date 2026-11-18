"""Classify report templates by equipment/service without changing legacy policies."""
import sqlalchemy as sa
from alembic import op

revision = "20261114_0061"
down_revision = "20261114_0060"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("laudo_templates") as batch:
        batch.add_column(sa.Column("categoria_equipamento", sa.String(100), nullable=True))
        batch.add_column(sa.Column("categoria_servico", sa.String(100), nullable=True))
    with op.batch_alter_table("laudos_tecnicos") as batch:
        batch.add_column(sa.Column("categoria_servico", sa.String(100), nullable=True))


def downgrade():
    connection = op.get_bind()
    for table, condition in (("laudo_templates", "categoria_equipamento IS NOT NULL OR categoria_servico IS NOT NULL"),
        ("laudos_tecnicos", "categoria_servico IS NOT NULL")):
        if connection.execute(sa.text(f"SELECT COUNT(*) FROM {table} WHERE {condition}")).scalar():
            raise RuntimeError("Downgrade recusado: preserve a classificação dos laudos e modelos em backup.")
    with op.batch_alter_table("laudos_tecnicos") as batch:
        batch.drop_column("categoria_servico")
    with op.batch_alter_table("laudo_templates") as batch:
        batch.drop_column("categoria_servico")
        batch.drop_column("categoria_equipamento")
