"""Add composite index on (gmail_account_id, is_starred) for starred filter

Revision ID: 20260630_005
Revises: 20260630_004
Create Date: 2026-06-30
"""

from alembic import op

revision = "20260630_005"
down_revision = "20260630_004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_index("ix_emails_account_starred", "emails", ["gmail_account_id", "is_starred"])


def downgrade() -> None:
    op.drop_index("ix_emails_account_starred", table_name="emails")
