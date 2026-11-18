"""Track provider acceptance separately from WhatsApp delivery.

Revision ID: 20261108_0057
Revises: 20261107_0056
"""
import sqlalchemy as sa
from alembic import op

revision = "20261108_0057"
down_revision = "20261107_0056"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("notifications") as batch:
        batch.add_column(sa.Column("provider_message_id", sa.String(255)))
        batch.add_column(sa.Column("provider_phone_number_id", sa.String(40)))
        batch.add_column(sa.Column("delivery_status", sa.String(30)))
        batch.add_column(sa.Column("delivery_updated_at", sa.DateTime()))
        batch.add_column(sa.Column("delivery_error_code", sa.Integer()))
        batch.create_index("ix_notifications_provider_message_id", ["provider_message_id"])


def downgrade():
    with op.batch_alter_table("notifications") as batch:
        batch.drop_index("ix_notifications_provider_message_id")
        for column in ("delivery_error_code", "delivery_updated_at", "delivery_status",
                       "provider_phone_number_id", "provider_message_id"):
            batch.drop_column(column)
