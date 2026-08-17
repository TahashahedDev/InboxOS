"""
SQLAlchemy ORM models for authentication and account management.

Design decisions:
- UUIDs for all primary keys (prevents enumeration attacks)
- Encrypted token storage (access + refresh stored as LargeBinary Fernet ciphertext)
- Separate OAuthToken tables per provider so credential isolation is explicit
- SyncState separated from GmailAccount (different update frequency, different jobs)
- SessionToken table for proper server-side refresh token revocation
"""

import uuid
from datetime import UTC, datetime

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    ForeignKey,
    LargeBinary,
    String,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin


class User(Base, TimestampMixin):
    __tablename__ = "users"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    email: Mapped[str] = mapped_column(String(254), unique=True, nullable=False, index=True)
    # google_id is nullable to support Outlook-only users
    google_id: Mapped[str | None] = mapped_column(
        String(64), unique=True, nullable=True, index=True
    )
    microsoft_id: Mapped[str | None] = mapped_column(
        String(64), unique=True, nullable=True, index=True
    )
    display_name: Mapped[str | None] = mapped_column(String(256))
    avatar_url: Mapped[str | None] = mapped_column(Text)
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    gmail_accounts: Mapped[list["GmailAccount"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )
    outlook_accounts: Mapped[list["OutlookAccount"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )
    session_tokens: Mapped[list["SessionToken"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )


class GmailAccount(Base, TimestampMixin):
    """
    Represents one connected Gmail account.
    A User may eventually have multiple GmailAccounts (multi-account support
    is deferred, but the schema supports it from day one).
    """

    __tablename__ = "gmail_accounts"
    __table_args__ = (UniqueConstraint("user_id", "email", name="uq_gmail_accounts_user_email"),)

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    email: Mapped[str] = mapped_column(String(254), nullable=False)
    google_id: Mapped[str] = mapped_column(String(64), nullable=False)
    display_name: Mapped[str | None] = mapped_column(String(256))
    avatar_url: Mapped[str | None] = mapped_column(Text)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    # Gmail History API — stored after every incremental sync
    gmail_history_id: Mapped[str | None] = mapped_column(String(64))
    last_full_sync_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Push notification expiry — must be renewed every 7 days
    gmail_watch_expiry: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    user: Mapped["User"] = relationship(back_populates="gmail_accounts")
    oauth_token: Mapped["OAuthToken | None"] = relationship(
        back_populates="gmail_account", uselist=False, cascade="all, delete-orphan"
    )
    sync_state: Mapped["SyncState | None"] = relationship(
        back_populates="gmail_account", uselist=False, cascade="all, delete-orphan"
    )
    emails: Mapped[list["Email"]] = relationship(  # type: ignore[name-defined]  # noqa: F821
        back_populates="gmail_account",
        cascade="all, delete-orphan",
        foreign_keys="[Email.gmail_account_id]",
    )
    sync_jobs: Mapped[list["SyncJob"]] = relationship(  # type: ignore[name-defined]  # noqa: F821
        back_populates="gmail_account",
        cascade="all, delete-orphan",
        foreign_keys="[SyncJob.gmail_account_id]",
    )
    rules: Mapped[list["Rule"]] = relationship(  # type: ignore[name-defined]  # noqa: F821
        back_populates="gmail_account", cascade="all, delete-orphan"
    )


class OutlookAccount(Base, TimestampMixin):
    """
    Represents one connected Outlook / Microsoft account.
    Parallel to GmailAccount — same structural role, different provider.
    """

    __tablename__ = "outlook_accounts"
    __table_args__ = (UniqueConstraint("user_id", "email", name="uq_outlook_accounts_user_email"),)

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    email: Mapped[str] = mapped_column(String(254), nullable=False)
    microsoft_id: Mapped[str] = mapped_column(String(128), nullable=False)
    display_name: Mapped[str | None] = mapped_column(String(256))
    avatar_url: Mapped[str | None] = mapped_column(Text)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    # Delta token for Microsoft Graph incremental sync (equivalent to gmail_history_id)
    delta_token: Mapped[str | None] = mapped_column(Text)
    last_full_sync_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Cached well-known folder IDs — fetched once on first sync
    inbox_folder_id: Mapped[str | None] = mapped_column(String(256))

    user: Mapped["User"] = relationship(back_populates="outlook_accounts")
    oauth_token: Mapped["OutlookOAuthToken | None"] = relationship(
        back_populates="outlook_account", uselist=False, cascade="all, delete-orphan"
    )
    emails: Mapped[list["Email"]] = relationship(  # type: ignore[name-defined]  # noqa: F821
        back_populates="outlook_account",
        cascade="all, delete-orphan",
        foreign_keys="[Email.outlook_account_id]",
    )
    sync_jobs: Mapped[list["SyncJob"]] = relationship(  # type: ignore[name-defined]  # noqa: F821
        back_populates="outlook_account",
        cascade="all, delete-orphan",
        foreign_keys="[SyncJob.outlook_account_id]",
    )


class OAuthToken(Base, TimestampMixin):
    """
    Stores encrypted Google OAuth tokens for a GmailAccount.

    - access_token_enc  : Fernet(Tier-1-key).encrypt(access_token)
    - refresh_token_enc : Fernet(Tier-1-key).encrypt(refresh_token)

    The raw token values are NEVER stored in plaintext.
    SELECT FOR UPDATE is used before refresh to prevent race conditions.
    """

    __tablename__ = "oauth_tokens"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    gmail_account_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("gmail_accounts.id", ondelete="CASCADE"),
        unique=True,  # one token record per account
        nullable=False,
    )
    access_token_enc: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    refresh_token_enc: Mapped[bytes | None] = mapped_column(LargeBinary, nullable=True)
    token_expiry: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    scopes: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    is_valid: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    last_refreshed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    gmail_account: Mapped["GmailAccount"] = relationship(back_populates="oauth_token")

    def is_expired(self, buffer_seconds: int = 600) -> bool:
        """
        Returns True if the access token will expire within buffer_seconds.
        The 10-minute buffer (from Inbox Zero) refreshes proactively so API
        calls never fail mid-flight due to token expiry.
        """
        from datetime import timedelta

        now = datetime.now(UTC)
        expiry = self.token_expiry
        if expiry.tzinfo is None:
            expiry = expiry.replace(tzinfo=UTC)
        return expiry - now < timedelta(seconds=buffer_seconds)


class OutlookOAuthToken(Base, TimestampMixin):
    """
    Stores encrypted Microsoft OAuth tokens for an OutlookAccount.
    Uses the same Fernet encryption as OAuthToken (Tier-1 key).
    """

    __tablename__ = "outlook_oauth_tokens"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    outlook_account_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("outlook_accounts.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
    )
    access_token_enc: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    refresh_token_enc: Mapped[bytes | None] = mapped_column(LargeBinary, nullable=True)
    token_expiry: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    scopes: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    is_valid: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    last_refreshed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    outlook_account: Mapped["OutlookAccount"] = relationship(back_populates="oauth_token")

    def is_expired(self, buffer_seconds: int = 600) -> bool:
        from datetime import timedelta

        now = datetime.now(UTC)
        expiry = self.token_expiry
        if expiry.tzinfo is None:
            expiry = expiry.replace(tzinfo=UTC)
        return expiry - now < timedelta(seconds=buffer_seconds)


class SyncState(Base, TimestampMixin):
    """
    Tracks Gmail sync progress for a GmailAccount.
    Separated from GmailAccount because it is updated far more frequently
    (after every incremental sync) while account metadata changes rarely.
    """

    __tablename__ = "sync_states"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    gmail_account_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("gmail_accounts.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
    )
    history_id: Mapped[str | None] = mapped_column(String(64))
    last_sync_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    full_sync_completed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    sync_page_token: Mapped[str | None] = mapped_column(Text)

    gmail_account: Mapped["GmailAccount"] = relationship(back_populates="sync_state")


class SessionToken(Base, TimestampMixin):
    """
    Server-side refresh token record.
    Only the SHA-256 hash of the raw token is stored.
    Revocation is instant: delete or mark this row.
    """

    __tablename__ = "session_tokens"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    user: Mapped["User"] = relationship(back_populates="session_tokens")

    def is_valid(self) -> bool:

        return self.revoked_at is None and self.expires_at > datetime.now(UTC)
