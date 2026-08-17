"""Add compound indexes for Outlook email queries

Revision ID: 20260802_008
Revises: 20260721_007
Create Date: 2026-08-02

Without these indexes, common Outlook inbox queries (sort by date, filter unread,
filter inbox, filter starred) require a full table scan after the single-column
outlook_account_id lookup. This mirrors the compound indexes that already exist
for Gmail accounts.
"""

from collections.abc import Sequence

from alembic import op

revision: str = "20260802_008"
down_revision: str | None = "20260721_007"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_index("ix_emails_outlook_date", "emails", ["outlook_account_id", "date"])
    op.create_index("ix_emails_outlook_read", "emails", ["outlook_account_id", "is_read"])
    op.create_index("ix_emails_outlook_inbox", "emails", ["outlook_account_id", "is_inbox"])
    op.create_index("ix_emails_outlook_starred", "emails", ["outlook_account_id", "is_starred"])


def downgrade() -> None:
    op.drop_index("ix_emails_outlook_starred", table_name="emails")
    op.drop_index("ix_emails_outlook_inbox", table_name="emails")
    op.drop_index("ix_emails_outlook_read", table_name="emails")
    op.drop_index("ix_emails_outlook_date", table_name="emails")
