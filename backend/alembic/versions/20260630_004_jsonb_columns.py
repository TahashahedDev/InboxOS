"""Convert label_ids and recipients from JSON to JSONB for containment queries

Revision ID: 20260630_004
Revises: 20260630_003_rules
Create Date: 2026-06-30
"""

from alembic import op

revision = "20260630_004"
down_revision = "20260630003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE emails ALTER COLUMN label_ids TYPE jsonb USING label_ids::jsonb")
    op.execute("ALTER TABLE emails ALTER COLUMN recipients TYPE jsonb USING recipients::jsonb")
    # GIN index for fast containment queries on label_ids
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_emails_label_ids_gin"
        " ON emails USING GIN (label_ids jsonb_path_ops)"
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS ix_emails_label_ids_gin")
    op.execute("ALTER TABLE emails ALTER COLUMN label_ids TYPE json USING label_ids::text::json")
    op.execute("ALTER TABLE emails ALTER COLUMN recipients TYPE json USING recipients::text::json")
