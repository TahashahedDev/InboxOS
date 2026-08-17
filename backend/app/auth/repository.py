"""
Data access layer for auth domain.

All queries are scoped by user_id or account_id — never fetch across users.
SELECT FOR UPDATE is used for token refresh to prevent concurrent refresh races.
"""

import uuid
from datetime import UTC, datetime

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.models import (
    GmailAccount,
    OAuthToken,
    OutlookAccount,
    OutlookOAuthToken,
    SessionToken,
    User,
)
from app.db.base import utcnow


class UserRepository:
    async def get_by_id(self, db: AsyncSession, user_id: uuid.UUID) -> User | None:
        result = await db.execute(select(User).where(User.id == user_id, User.deleted_at.is_(None)))
        return result.scalar_one_or_none()

    async def get_by_google_id(self, db: AsyncSession, google_id: str) -> User | None:
        result = await db.execute(
            select(User).where(User.google_id == google_id, User.deleted_at.is_(None))
        )
        return result.scalar_one_or_none()

    async def get_by_microsoft_id(self, db: AsyncSession, microsoft_id: str) -> User | None:
        result = await db.execute(
            select(User).where(User.microsoft_id == microsoft_id, User.deleted_at.is_(None))
        )
        return result.scalar_one_or_none()

    async def get_by_email(self, db: AsyncSession, email: str) -> User | None:
        result = await db.execute(
            select(User).where(User.email == email, User.deleted_at.is_(None))
        )
        return result.scalar_one_or_none()

    async def upsert_from_google(
        self,
        db: AsyncSession,
        google_id: str,
        email: str,
        display_name: str | None,
        avatar_url: str | None,
    ) -> User:
        user = await self.get_by_google_id(db, google_id)
        if user is None:
            user = User(
                google_id=google_id,
                email=email,
                display_name=display_name,
                avatar_url=avatar_url,
                last_login_at=utcnow(),
            )
            db.add(user)
        else:
            user.email = email
            user.display_name = display_name
            user.avatar_url = avatar_url
            user.last_login_at = utcnow()
        await db.flush()
        return user

    async def upsert_from_microsoft(
        self,
        db: AsyncSession,
        microsoft_id: str,
        email: str,
        display_name: str | None,
        avatar_url: str | None,
    ) -> User:
        user = await self.get_by_microsoft_id(db, microsoft_id)
        if user is None:
            # Link to an existing account with the same email (e.g. Gmail user adding Outlook).
            user = await self.get_by_email(db, email)
        if user is None:
            user = User(
                microsoft_id=microsoft_id,
                email=email,
                display_name=display_name,
                avatar_url=avatar_url,
                last_login_at=utcnow(),
            )
            db.add(user)
        else:
            user.microsoft_id = microsoft_id
            user.email = email
            if display_name:
                user.display_name = display_name
            if avatar_url:
                user.avatar_url = avatar_url
            user.last_login_at = utcnow()
        await db.flush()
        return user


class GmailAccountRepository:
    async def get_by_id(self, db: AsyncSession, account_id: uuid.UUID) -> GmailAccount | None:
        result = await db.execute(select(GmailAccount).where(GmailAccount.id == account_id))
        return result.scalar_one_or_none()

    async def get_active_by_user_id(
        self, db: AsyncSession, user_id: uuid.UUID
    ) -> GmailAccount | None:
        result = await db.execute(
            select(GmailAccount).where(
                GmailAccount.user_id == user_id,
                GmailAccount.is_active.is_(True),
            )
        )
        return result.scalar_one_or_none()

    async def upsert_from_google(
        self,
        db: AsyncSession,
        user_id: uuid.UUID,
        google_id: str,
        email: str,
        display_name: str | None,
        avatar_url: str | None,
    ) -> GmailAccount:
        result = await db.execute(
            select(GmailAccount).where(
                GmailAccount.user_id == user_id,
                GmailAccount.email == email,
            )
        )
        account = result.scalar_one_or_none()
        if account is None:
            account = GmailAccount(
                user_id=user_id,
                google_id=google_id,
                email=email,
                display_name=display_name,
                avatar_url=avatar_url,
                is_active=True,
            )
            db.add(account)
        else:
            account.google_id = google_id
            account.display_name = display_name
            account.avatar_url = avatar_url
            account.is_active = True
        await db.flush()
        return account


class OutlookAccountRepository:
    async def get_by_id(self, db: AsyncSession, account_id: uuid.UUID) -> OutlookAccount | None:
        result = await db.execute(select(OutlookAccount).where(OutlookAccount.id == account_id))
        return result.scalar_one_or_none()

    async def get_active_by_user_id(
        self, db: AsyncSession, user_id: uuid.UUID
    ) -> OutlookAccount | None:
        result = await db.execute(
            select(OutlookAccount).where(
                OutlookAccount.user_id == user_id,
                OutlookAccount.is_active.is_(True),
            )
        )
        return result.scalar_one_or_none()

    async def upsert_from_microsoft(
        self,
        db: AsyncSession,
        user_id: uuid.UUID,
        microsoft_id: str,
        email: str,
        display_name: str | None,
        avatar_url: str | None,
    ) -> OutlookAccount:
        result = await db.execute(
            select(OutlookAccount).where(
                OutlookAccount.user_id == user_id,
                OutlookAccount.email == email,
            )
        )
        account = result.scalar_one_or_none()
        if account is None:
            account = OutlookAccount(
                user_id=user_id,
                microsoft_id=microsoft_id,
                email=email,
                display_name=display_name,
                avatar_url=avatar_url,
                is_active=True,
            )
            db.add(account)
        else:
            account.microsoft_id = microsoft_id
            account.display_name = display_name
            account.avatar_url = avatar_url
            account.is_active = True
        await db.flush()
        return account


class OAuthTokenRepository:
    async def get_by_account_id(self, db: AsyncSession, account_id: uuid.UUID) -> OAuthToken | None:
        result = await db.execute(
            select(OAuthToken).where(OAuthToken.gmail_account_id == account_id)
        )
        return result.scalar_one_or_none()

    async def get_by_account_id_for_update(
        self, db: AsyncSession, account_id: uuid.UUID
    ) -> OAuthToken | None:
        """
        SELECT FOR UPDATE — prevents concurrent token refresh races.
        Works on both PostgreSQL (row lock) and SQLite WAL mode.
        """
        result = await db.execute(
            select(OAuthToken).where(OAuthToken.gmail_account_id == account_id).with_for_update()
        )
        return result.scalar_one_or_none()

    async def upsert(
        self,
        db: AsyncSession,
        account_id: uuid.UUID,
        access_token_enc: bytes,
        refresh_token_enc: bytes | None,
        token_expiry: datetime,
        scopes: list[str],
    ) -> OAuthToken:
        token = await self.get_by_account_id(db, account_id)
        if token is None:
            token = OAuthToken(
                gmail_account_id=account_id,
                access_token_enc=access_token_enc,
                refresh_token_enc=refresh_token_enc,
                token_expiry=token_expiry,
                scopes=scopes,
                is_valid=True,
            )
            db.add(token)
        else:
            token.access_token_enc = access_token_enc
            if refresh_token_enc is not None:
                token.refresh_token_enc = refresh_token_enc
            token.token_expiry = token_expiry
            token.scopes = scopes
            token.is_valid = True
            token.last_refreshed_at = utcnow()
        await db.flush()
        return token

    async def mark_invalid(self, db: AsyncSession, account_id: uuid.UUID) -> None:
        await db.execute(
            update(OAuthToken)
            .where(OAuthToken.gmail_account_id == account_id)
            .values(is_valid=False)
        )


class OutlookOAuthTokenRepository:
    async def get_by_account_id(
        self, db: AsyncSession, account_id: uuid.UUID
    ) -> OutlookOAuthToken | None:
        result = await db.execute(
            select(OutlookOAuthToken).where(OutlookOAuthToken.outlook_account_id == account_id)
        )
        return result.scalar_one_or_none()

    async def get_by_account_id_for_update(
        self, db: AsyncSession, account_id: uuid.UUID
    ) -> OutlookOAuthToken | None:
        result = await db.execute(
            select(OutlookOAuthToken)
            .where(OutlookOAuthToken.outlook_account_id == account_id)
            .with_for_update()
        )
        return result.scalar_one_or_none()

    async def upsert(
        self,
        db: AsyncSession,
        account_id: uuid.UUID,
        access_token_enc: bytes,
        refresh_token_enc: bytes | None,
        token_expiry: datetime,
        scopes: list[str],
    ) -> OutlookOAuthToken:
        token = await self.get_by_account_id(db, account_id)
        if token is None:
            token = OutlookOAuthToken(
                outlook_account_id=account_id,
                access_token_enc=access_token_enc,
                refresh_token_enc=refresh_token_enc,
                token_expiry=token_expiry,
                scopes=scopes,
                is_valid=True,
            )
            db.add(token)
        else:
            token.access_token_enc = access_token_enc
            if refresh_token_enc is not None:
                token.refresh_token_enc = refresh_token_enc
            token.token_expiry = token_expiry
            token.scopes = scopes
            token.is_valid = True
            token.last_refreshed_at = utcnow()
        await db.flush()
        return token

    async def mark_invalid(self, db: AsyncSession, account_id: uuid.UUID) -> None:
        await db.execute(
            update(OutlookOAuthToken)
            .where(OutlookOAuthToken.outlook_account_id == account_id)
            .values(is_valid=False)
        )


class SessionTokenRepository:
    async def create(
        self,
        db: AsyncSession,
        user_id: uuid.UUID,
        token_hash: str,
        expires_at: datetime,
    ) -> SessionToken:
        token = SessionToken(user_id=user_id, token_hash=token_hash, expires_at=expires_at)
        db.add(token)
        await db.flush()
        return token

    async def get_valid_by_hash(self, db: AsyncSession, token_hash: str) -> SessionToken | None:
        result = await db.execute(
            select(SessionToken).where(
                SessionToken.token_hash == token_hash,
                SessionToken.revoked_at.is_(None),
                SessionToken.expires_at > datetime.now(UTC),
            )
        )
        return result.scalar_one_or_none()

    async def revoke(self, db: AsyncSession, token_hash: str) -> None:
        await db.execute(
            update(SessionToken)
            .where(SessionToken.token_hash == token_hash)
            .values(revoked_at=utcnow())
        )

    async def revoke_all_for_user(self, db: AsyncSession, user_id: uuid.UUID) -> None:
        await db.execute(
            update(SessionToken)
            .where(SessionToken.user_id == user_id, SessionToken.revoked_at.is_(None))
            .values(revoked_at=utcnow())
        )


# Module-level singletons — no state, safe to share
user_repo = UserRepository()
gmail_account_repo = GmailAccountRepository()
outlook_account_repo = OutlookAccountRepository()
oauth_token_repo = OAuthTokenRepository()
outlook_oauth_token_repo = OutlookOAuthTokenRepository()
session_token_repo = SessionTokenRepository()
