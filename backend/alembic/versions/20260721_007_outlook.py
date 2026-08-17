"""Add Outlook provider support

Revision ID: 20260721_007
Revises: 20260630_006
Create Date: 2026-07-21

Changes:
- users: make google_id nullable, add microsoft_id nullable unique
- New table: outlook_accounts
- New table: outlook_oauth_tokens
- emails: make gmail_account_id nullable, add outlook_account_id nullable FK
           add unique constraint for (outlook_account_id, gmail_message_id)
           expand gmail_message_id to 256 chars (Outlook IDs are longer)
           expand thread_id to 256 chars
- sync_jobs: make gmail_account_id nullable, add outlook_account_id nullable FK
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260721_007"
down_revision: str | None = "20260630_006"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # 1. users — make google_id nullable, add microsoft_id
    with op.batch_alter_table("users") as batch_op:
        batch_op.alter_column("google_id", nullable=True, existing_type=sa.String(64))
        batch_op.add_column(sa.Column("microsoft_id", sa.String(64), nullable=True))
    op.create_index("ix_users_microsoft_id", "users", ["microsoft_id"], unique=True)

    # 2. New table: outlook_accounts
    op.create_table(
        "outlook_accounts",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("email", sa.String(254), nullable=False),
        sa.Column("microsoft_id", sa.String(128), nullable=False),
        sa.Column("display_name", sa.String(256), nullable=True),
        sa.Column("avatar_url", sa.Text(), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, default=True),
        sa.Column("delta_token", sa.Text(), nullable=True),
        sa.Column("last_full_sync_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("inbox_folder_id", sa.String(256), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", "email", name="uq_outlook_accounts_user_email"),
    )
    op.create_index("ix_outlook_accounts_user_id", "outlook_accounts", ["user_id"])

    # 3. New table: outlook_oauth_tokens
    op.create_table(
        "outlook_oauth_tokens",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("outlook_account_id", sa.Uuid(), nullable=False),
        sa.Column("access_token_enc", sa.LargeBinary(), nullable=False),
        sa.Column("refresh_token_enc", sa.LargeBinary(), nullable=True),
        sa.Column("token_expiry", sa.DateTime(timezone=True), nullable=False),
        sa.Column("scopes", sa.JSON(), nullable=False),
        sa.Column("is_valid", sa.Boolean(), nullable=False, default=True),
        sa.Column("last_refreshed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["outlook_account_id"], ["outlook_accounts.id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("outlook_account_id"),
    )

    # 4. emails — expand column widths, make gmail_account_id nullable, add outlook_account_id
    with op.batch_alter_table("emails") as batch_op:
        batch_op.alter_column("gmail_account_id", nullable=True, existing_type=sa.Uuid())
        batch_op.alter_column(
            "gmail_message_id",
            existing_type=sa.String(32),
            type_=sa.String(256),
            nullable=False,
        )
        batch_op.alter_column(
            "thread_id",
            existing_type=sa.String(32),
            type_=sa.String(256),
            nullable=False,
        )
        batch_op.add_column(sa.Column("outlook_account_id", sa.Uuid(), nullable=True))

    op.create_foreign_key(
        "fk_emails_outlook_account_id",
        "emails",
        "outlook_accounts",
        ["outlook_account_id"],
        ["id"],
        ondelete="CASCADE",
    )
    op.create_index("ix_emails_outlook_account_id", "emails", ["outlook_account_id"])
    op.create_unique_constraint(
        "uq_emails_outlook_account_message",
        "emails",
        ["outlook_account_id", "gmail_message_id"],
    )

    # 5. sync_jobs — make gmail_account_id nullable, add outlook_account_id
    with op.batch_alter_table("sync_jobs") as batch_op:
        batch_op.alter_column("gmail_account_id", nullable=True, existing_type=sa.Uuid())
        batch_op.add_column(sa.Column("outlook_account_id", sa.Uuid(), nullable=True))

    op.create_foreign_key(
        "fk_sync_jobs_outlook_account_id",
        "sync_jobs",
        "outlook_accounts",
        ["outlook_account_id"],
        ["id"],
        ondelete="CASCADE",
    )
    op.create_index("ix_sync_jobs_outlook_account_id", "sync_jobs", ["outlook_account_id"])


def downgrade() -> None:
    op.drop_index("ix_sync_jobs_outlook_account_id", table_name="sync_jobs")
    op.drop_constraint("fk_sync_jobs_outlook_account_id", "sync_jobs", type_="foreignkey")
    with op.batch_alter_table("sync_jobs") as batch_op:
        batch_op.drop_column("outlook_account_id")
        batch_op.alter_column("gmail_account_id", nullable=False, existing_type=sa.Uuid())

    op.drop_constraint("uq_emails_outlook_account_message", "emails", type_="unique")
    op.drop_index("ix_emails_outlook_account_id", table_name="emails")
    op.drop_constraint("fk_emails_outlook_account_id", "emails", type_="foreignkey")
    with op.batch_alter_table("emails") as batch_op:
        batch_op.drop_column("outlook_account_id")
        batch_op.alter_column("gmail_account_id", nullable=False, existing_type=sa.Uuid())
        batch_op.alter_column("gmail_message_id", existing_type=sa.String(256), type_=sa.String(32))
        batch_op.alter_column("thread_id", existing_type=sa.String(256), type_=sa.String(32))

    op.drop_table("outlook_oauth_tokens")
    op.drop_table("outlook_accounts")
    op.drop_index("ix_users_microsoft_id", table_name="users")
    with op.batch_alter_table("users") as batch_op:
        batch_op.drop_column("microsoft_id")
        batch_op.alter_column("google_id", nullable=False, existing_type=sa.String(64))
