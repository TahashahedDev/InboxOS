"""
Email storage model.

Stores message metadata for both Gmail and Outlook accounts.
Exactly one of gmail_account_id or outlook_account_id is set per row.
Boolean columns (is_read, is_starred, is_inbox, is_important) allow efficient
WHERE filtering without JSON contains queries on label_ids.
"""

import uuid

from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    ForeignKey,
    Index,
    String,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin


class Email(Base, TimestampMixin):
    __tablename__ = "emails"
    __table_args__ = (
        # Gmail: uniqueness on (gmail_account_id, gmail_message_id)
        UniqueConstraint("gmail_account_id", "gmail_message_id", name="uq_emails_account_message"),
        # Outlook: uniqueness on (outlook_account_id, gmail_message_id) — reuses gmail_message_id
        UniqueConstraint(
            "outlook_account_id",
            "gmail_message_id",
            name="uq_emails_outlook_account_message",
        ),
        Index("ix_emails_account_date", "gmail_account_id", "date"),
        Index("ix_emails_account_read", "gmail_account_id", "is_read"),
        Index("ix_emails_account_inbox", "gmail_account_id", "is_inbox"),
        Index("ix_emails_account_starred", "gmail_account_id", "is_starred"),
        Index("ix_emails_outlook_date", "outlook_account_id", "date"),
        Index("ix_emails_outlook_read", "outlook_account_id", "is_read"),
        Index("ix_emails_outlook_inbox", "outlook_account_id", "is_inbox"),
        Index("ix_emails_outlook_starred", "outlook_account_id", "is_starred"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    # Exactly one of these is set. gmail_account_id is nullable to support Outlook rows.
    gmail_account_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("gmail_accounts.id", ondelete="CASCADE"), nullable=True, index=True
    )
    outlook_account_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("outlook_accounts.id", ondelete="CASCADE"), nullable=True, index=True
    )
    # Message ID from the provider (Gmail message ID or Outlook message ID)
    gmail_message_id: Mapped[str] = mapped_column(String(256), nullable=False)
    thread_id: Mapped[str] = mapped_column(String(256), nullable=False)

    # Headers
    subject: Mapped[str | None] = mapped_column(Text)
    sender_name: Mapped[str | None] = mapped_column(String(256))
    sender_email: Mapped[str | None] = mapped_column(String(254))
    recipients: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    snippet: Mapped[str] = mapped_column(Text, default="", nullable=False)

    # Timestamps
    date: Mapped[int | None] = mapped_column(BigInteger)  # Unix ms

    # Label state (fast filtering columns)
    is_read: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_starred: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_inbox: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_important: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    # All label IDs for display (JSON in model; column is JSONB in PostgreSQL via migration)
    label_ids: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    history_id: Mapped[str | None] = mapped_column(String(256))

    gmail_account: Mapped["GmailAccount"] = relationship(  # type: ignore[name-defined]  # noqa: F821
        back_populates="emails",
        foreign_keys=[gmail_account_id],
    )
    outlook_account: Mapped["OutlookAccount"] = relationship(  # type: ignore[name-defined]  # noqa: F821
        back_populates="emails",
        foreign_keys=[outlook_account_id],
    )


class SyncJob(Base, TimestampMixin):
    __tablename__ = "sync_jobs"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    # Exactly one of these is set per row
    gmail_account_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("gmail_accounts.id", ondelete="CASCADE"), nullable=True, index=True
    )
    outlook_account_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("outlook_accounts.id", ondelete="CASCADE"), nullable=True, index=True
    )
    sync_type: Mapped[str] = mapped_column(String(16), default="full", nullable=False)
    status: Mapped[str] = mapped_column(String(16), default="pending", nullable=False)
    total_messages: Mapped[int | None] = mapped_column(BigInteger)
    processed_messages: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)
    error_message: Mapped[str | None] = mapped_column(Text)
    started_at: Mapped[int | None] = mapped_column(BigInteger)  # Unix ms
    completed_at: Mapped[int | None] = mapped_column(BigInteger)  # Unix ms

    gmail_account: Mapped["GmailAccount"] = relationship(  # type: ignore[name-defined]  # noqa: F821
        back_populates="sync_jobs",
        foreign_keys=[gmail_account_id],
    )
    outlook_account: Mapped["OutlookAccount"] = relationship(  # type: ignore[name-defined]  # noqa: F821
        back_populates="sync_jobs",
        foreign_keys=[outlook_account_id],
    )
