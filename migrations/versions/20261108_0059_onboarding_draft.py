"""Persist encrypted tenant onboarding drafts.

Revision ID: 20261108_0059
Revises: 20261108_0058
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import mysql

revision = "20261108_0059"
down_revision = "20261108_0058"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("configuracoes") as batch:
        batch.add_column(sa.Column("onboarding_data", sa.Text().with_variant(mysql.LONGTEXT(), "mysql"), nullable=True))


def downgrade():
    with op.batch_alter_table("configuracoes") as batch:
        batch.drop_column("onboarding_data")
