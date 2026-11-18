"""Store service line items for order profitability reports."""
import sqlalchemy as sa
from alembic import op

revision = "20261116_0066"
down_revision = "20261116_0065"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "service_executions",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("organization_id", sa.Integer(), nullable=False),
        sa.Column("order_id", sa.Integer(), nullable=False),
        sa.Column("catalog_service_id", sa.Integer(), nullable=True),
        sa.Column("created_by_id", sa.Integer(), nullable=True),
        sa.Column("service_name", sa.String(length=300), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("unit_price", sa.Numeric(10, 2), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.CheckConstraint("quantity > 0", name="ck_service_execution_quantity_positive"),
        sa.CheckConstraint("unit_price >= 0", name="ck_service_execution_unit_price_nonnegative"),
        sa.ForeignKeyConstraint(["catalog_service_id"], ["defeitos_padrao.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["created_by_id"], ["usuarios.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["order_id"], ["ordens_servico.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_service_exec_org_order", "service_executions", ["organization_id", "order_id"])
    op.create_index("ix_service_exec_org_catalog", "service_executions", ["organization_id", "catalog_service_id"])


def downgrade():
    bind = op.get_bind()
    if bind.execute(sa.text("SELECT COUNT(*) FROM service_executions")).scalar():
        raise RuntimeError("Downgrade recusado: serviços executados possuem histórico financeiro.")
    op.drop_index("ix_service_exec_org_catalog", table_name="service_executions")
    op.drop_index("ix_service_exec_org_order", table_name="service_executions")
    op.drop_table("service_executions")
