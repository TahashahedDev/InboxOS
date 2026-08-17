"""Add priority column to rules table

Revision ID: 20260630_006
Revises: 20260630_005
Create Date: 2026-06-30
"""

import sqlalchemy as sa

from alembic import op

revision = "20260630_006"
down_revision = "20260630_005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "rules",
        sa.Column("priority", sa.Integer(), nullable=False, server_default="0"),
    )
    op.create_index("ix_rules_account_priority", "rules", ["gmail_account_id", "priority"])


def downgrade() -> None:
    op.drop_index("ix_rules_account_priority", table_name="rules")
    op.drop_column("rules", "priority")
