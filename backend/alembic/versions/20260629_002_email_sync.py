"""email and sync_jobs tables

Revision ID: 20260629_002
Revises: 20260629_001
Create Date: 2026-06-29

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260629002"
down_revision: str | None = "20260629001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "emails",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("gmail_account_id", sa.Uuid(), nullable=False),
        sa.Column("gmail_message_id", sa.String(32), nullable=False),
        sa.Column("thread_id", sa.String(32), nullable=False),
        sa.Column("subject", sa.Text(), nullable=True),
        sa.Column("sender_name", sa.String(256), nullable=True),
        sa.Column("sender_email", sa.String(254), nullable=True),
        sa.Column("recipients", sa.JSON(), nullable=False),
        sa.Column("snippet", sa.Text(), nullable=False),
        sa.Column("date", sa.BigInteger(), nullable=True),
        sa.Column("is_read", sa.Boolean(), nullable=False),
        sa.Column("is_starred", sa.Boolean(), nullable=False),
        sa.Column("is_inbox", sa.Boolean(), nullable=False),
        sa.Column("is_important", sa.Boolean(), nullable=False),
        sa.Column("label_ids", sa.JSON(), nullable=False),
        sa.Column("history_id", sa.String(32), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["gmail_account_id"], ["gmail_accounts.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "gmail_account_id", "gmail_message_id", name="uq_emails_account_message"
        ),
    )
    op.create_index("ix_emails_gmail_account_id", "emails", ["gmail_account_id"])
    op.create_index("ix_emails_account_date", "emails", ["gmail_account_id", "date"])
    op.create_index("ix_emails_account_read", "emails", ["gmail_account_id", "is_read"])
    op.create_index("ix_emails_account_inbox", "emails", ["gmail_account_id", "is_inbox"])

    op.create_table(
        "sync_jobs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("gmail_account_id", sa.Uuid(), nullable=False),
        sa.Column("sync_type", sa.String(16), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("total_messages", sa.BigInteger(), nullable=True),
        sa.Column("processed_messages", sa.BigInteger(), nullable=False),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("started_at", sa.BigInteger(), nullable=True),
        sa.Column("completed_at", sa.BigInteger(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["gmail_account_id"], ["gmail_accounts.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_sync_jobs_gmail_account_id", "sync_jobs", ["gmail_account_id"])


def downgrade() -> None:
    op.drop_index("ix_sync_jobs_gmail_account_id", table_name="sync_jobs")
    op.drop_table("sync_jobs")
    op.drop_index("ix_emails_account_inbox", table_name="emails")
    op.drop_index("ix_emails_account_read", table_name="emails")
    op.drop_index("ix_emails_account_date", table_name="emails")
    op.drop_index("ix_emails_gmail_account_id", table_name="emails")
    op.drop_table("emails")
