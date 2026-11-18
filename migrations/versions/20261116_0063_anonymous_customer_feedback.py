"""Store only monthly, tenant-scoped customer satisfaction aggregates."""
import sqlalchemy as sa
from alembic import op

revision = "20261116_0063"
down_revision = "20261114_0062"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "feedback_aggregates",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("organization_id", sa.Integer(), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("period_start", sa.Date(), nullable=False),
        sa.Column("response_count", sa.Integer(), nullable=False),
        sa.Column("service_score_sum", sa.Integer(), nullable=False),
        sa.Column("communication_score_sum", sa.Integer(), nullable=False),
        sa.Column("recommend_count", sa.Integer(), nullable=False),
        sa.UniqueConstraint("organization_id", "period_start", name="uq_feedback_org_period"),
        sa.CheckConstraint("response_count > 0", name="ck_feedback_count_positive"),
        sa.CheckConstraint(
            "service_score_sum >= response_count AND service_score_sum <= response_count * 5",
            name="ck_feedback_service_score_range",
        ),
        sa.CheckConstraint(
            "communication_score_sum >= response_count AND communication_score_sum <= response_count * 5",
            name="ck_feedback_communication_score_range",
        ),
        sa.CheckConstraint(
            "recommend_count >= 0 AND recommend_count <= response_count",
            name="ck_feedback_recommend_range",
        ),
    )


def downgrade():
    if op.get_bind().execute(sa.text("SELECT COUNT(*) FROM feedback_aggregates")).scalar():
        raise RuntimeError("Downgrade recusado: exporte os indicadores agregados de satisfação antes.")
    op.drop_table("feedback_aggregates")
