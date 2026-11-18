"""Add tenant-scoped purchase requests with approval and receipt states."""
import sqlalchemy as sa
from alembic import op

revision = "20261116_0064"
down_revision = "20261116_0063"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "purchase_requests",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("organization_id", sa.Integer(), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("supplier_id", sa.Integer(), sa.ForeignKey("fornecedores.id"), nullable=False),
        sa.Column("requested_by_id", sa.Integer(), sa.ForeignKey("usuarios.id"), nullable=False),
        sa.Column("decided_by_id", sa.Integer(), sa.ForeignKey("usuarios.id"), nullable=True),
        sa.Column("received_by_id", sa.Integer(), sa.ForeignKey("usuarios.id"), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="requested"),
        sa.Column("notes", sa.String(length=300), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("decided_at", sa.DateTime(), nullable=True),
        sa.Column("received_at", sa.DateTime(), nullable=True),
        sa.CheckConstraint(
            "status IN ('requested', 'approved', 'rejected', 'received')",
            name="ck_purchase_request_status",
        ),
    )
    op.create_index("ix_purchase_requests_organization_id", "purchase_requests", ["organization_id"])
    op.create_index("ix_purchase_requests_supplier_id", "purchase_requests", ["supplier_id"])
    op.create_index("ix_purchase_requests_status", "purchase_requests", ["status"])
    op.create_index("ix_purchase_requests_org_status_created", "purchase_requests", [
        "organization_id", "status", "created_at",
    ])

    op.create_table(
        "purchase_request_lines",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("request_id", sa.Integer(), nullable=False),
        sa.Column("organization_id", sa.Integer(), nullable=False),
        sa.Column("part_id", sa.Integer(), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("unit_cost", sa.Numeric(10, 2), nullable=False),
        sa.Column("received_lot_id", sa.Integer(), nullable=True),
        sa.CheckConstraint("quantity > 0", name="ck_purchase_request_line_quantity"),
        sa.CheckConstraint("unit_cost >= 0", name="ck_purchase_request_line_cost"),
        sa.UniqueConstraint("request_id", "part_id", name="uq_purchase_request_part"),
        sa.UniqueConstraint("received_lot_id", name="uq_purchase_request_lines_received_lot_id"),
        sa.ForeignKeyConstraint(["request_id"], ["purchase_requests.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"]),
        sa.ForeignKeyConstraint(["part_id"], ["pecas.id"]),
        sa.ForeignKeyConstraint(["received_lot_id"], ["inventory_lots.id"]),
    )
    op.create_index("ix_purchase_request_lines_request_id", "purchase_request_lines", ["request_id"])
    op.create_index("ix_purchase_request_lines_organization_id", "purchase_request_lines", ["organization_id"])
    op.create_index("ix_purchase_request_lines_part_id", "purchase_request_lines", ["part_id"])


def downgrade():
    connection = op.get_bind()
    if connection.execute(sa.text("SELECT COUNT(*) FROM purchase_requests")).scalar():
        raise RuntimeError("Downgrade recusado: exporte ou conclua os pedidos de compra antes.")
    op.drop_index("ix_purchase_request_lines_part_id", table_name="purchase_request_lines")
    op.drop_index("ix_purchase_request_lines_organization_id", table_name="purchase_request_lines")
    op.drop_index("ix_purchase_request_lines_request_id", table_name="purchase_request_lines")
    op.drop_table("purchase_request_lines")
    op.drop_index("ix_purchase_requests_org_status_created", table_name="purchase_requests")
    op.drop_index("ix_purchase_requests_status", table_name="purchase_requests")
    op.drop_index("ix_purchase_requests_supplier_id", table_name="purchase_requests")
    op.drop_index("ix_purchase_requests_organization_id", table_name="purchase_requests")
    op.drop_table("purchase_requests")
