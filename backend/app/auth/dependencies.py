"""
FastAPI dependency injection for authenticated endpoints.

Usage:
    @router.get("/protected")
    async def protected(user: CurrentUser, db: DBSession):
        ...

    @router.get("/gmail-required")
    async def gmail(account: CurrentGmailAccount, db: DBSession):
        ...

    @router.get("/any-email-account")
    async def any_email(account: CurrentEmailAccount, db: DBSession):
        ...  # works for both Gmail and Outlook users
"""

import uuid
from dataclasses import dataclass
from typing import Annotated, Literal

from fastapi import Cookie, Depends, Header, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.models import GmailAccount, OutlookAccount, User
from app.auth.repository import gmail_account_repo, outlook_account_repo, user_repo
from app.core.exceptions import AuthError
from app.core.security import decode_access_token
from app.db.session import get_db


async def get_current_user(
    db: AsyncSession = Depends(get_db),
    inboxos_token: str | None = Cookie(default=None),
    authorization: str | None = Header(default=None),
) -> User:
    """
    Extract and validate the InboxOS access JWT.
    Accepts token from cookie (browser) or Authorization header (API clients).
    """
    token: str | None = inboxos_token

    if token is None and authorization is not None:
        parts = authorization.split(" ", 1)
        if len(parts) == 2 and parts[0].lower() == "bearer":
            token = parts[1]

    if token is None:
        raise AuthError("UNAUTHENTICATED", "Authentication required.")

    user_id_str = decode_access_token(token)
    user = await user_repo.get_by_id(db, uuid.UUID(user_id_str))
    if user is None:
        raise AuthError("USER_NOT_FOUND", "Authenticated user not found.")
    return user


async def get_current_gmail_account(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> GmailAccount:
    """Requires an active connected Gmail account in addition to authentication."""
    account = await gmail_account_repo.get_active_by_user_id(db, user.id)
    if account is None:
        raise AuthError(
            "NO_GMAIL_ACCOUNT",
            "No connected Gmail account. Please connect your Gmail account first.",
        )
    return account


@dataclass
class ConnectedAccount:
    """
    Unified wrapper for either a Gmail or Outlook account.
    Used by email endpoints that work for both providers.
    """

    id: uuid.UUID
    provider: Literal["gmail", "outlook"]
    email: str
    display_name: str | None
    gmail_account: GmailAccount | None = None
    outlook_account: OutlookAccount | None = None


async def get_current_email_account(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ConnectedAccount:
    """
    Returns the active email account for the current user.
    Prefers Gmail if both are connected; falls through to Outlook.
    """
    gmail_account = await gmail_account_repo.get_active_by_user_id(db, user.id)
    if gmail_account:
        return ConnectedAccount(
            id=gmail_account.id,
            provider="gmail",
            email=gmail_account.email,
            display_name=gmail_account.display_name,
            gmail_account=gmail_account,
        )

    outlook_account = await outlook_account_repo.get_active_by_user_id(db, user.id)
    if outlook_account:
        return ConnectedAccount(
            id=outlook_account.id,
            provider="outlook",
            email=outlook_account.email,
            display_name=outlook_account.display_name,
            outlook_account=outlook_account,
        )

    raise AuthError(
        "NO_EMAIL_ACCOUNT",
        "No connected email account. Please connect Gmail or Outlook first.",
    )


async def get_current_outlook_account(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> OutlookAccount:
    """Requires an active connected Outlook account in addition to authentication."""
    account = await outlook_account_repo.get_active_by_user_id(db, user.id)
    if account is None:
        raise AuthError(
            "NO_OUTLOOK_ACCOUNT",
            "No connected Outlook account. Please connect your Outlook account first.",
        )
    return account


async def get_all_connected_accounts(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[ConnectedAccount]:
    """Returns all active connected accounts for the current user (may be empty)."""
    accounts = []
    gmail_account = await gmail_account_repo.get_active_by_user_id(db, user.id)
    if gmail_account:
        accounts.append(
            ConnectedAccount(
                id=gmail_account.id,
                provider="gmail",
                email=gmail_account.email,
                display_name=gmail_account.display_name,
                gmail_account=gmail_account,
            )
        )
    outlook_account = await outlook_account_repo.get_active_by_user_id(db, user.id)
    if outlook_account:
        accounts.append(
            ConnectedAccount(
                id=outlook_account.id,
                provider="outlook",
                email=outlook_account.email,
                display_name=outlook_account.display_name,
                outlook_account=outlook_account,
            )
        )
    return accounts


async def resolve_account_context(
    account_id: uuid.UUID | None = Query(
        default=None, description="Specific account UUID; omit for all connected accounts"
    ),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[ConnectedAccount]:
    """
    Returns the set of accounts to operate on.
    If account_id is provided, returns only that account (must belong to user).
    If omitted, returns all connected accounts.
    """
    accounts: list[ConnectedAccount] = []
    gmail_account = await gmail_account_repo.get_active_by_user_id(db, user.id)
    if gmail_account:
        accounts.append(
            ConnectedAccount(
                id=gmail_account.id,
                provider="gmail",
                email=gmail_account.email,
                display_name=gmail_account.display_name,
                gmail_account=gmail_account,
            )
        )
    outlook_account = await outlook_account_repo.get_active_by_user_id(db, user.id)
    if outlook_account:
        accounts.append(
            ConnectedAccount(
                id=outlook_account.id,
                provider="outlook",
                email=outlook_account.email,
                display_name=outlook_account.display_name,
                outlook_account=outlook_account,
            )
        )

    if not accounts:
        raise AuthError(
            "NO_EMAIL_ACCOUNT",
            "No connected email account. Please connect Gmail or Outlook first.",
        )

    if account_id is None:
        return accounts

    for acc in accounts:
        if acc.id == account_id:
            return [acc]

    raise AuthError(
        "ACCOUNT_NOT_FOUND",
        "Account not found or does not belong to your user.",
    )


# Typed aliases for route signatures
CurrentUser = Annotated[User, Depends(get_current_user)]
CurrentGmailAccount = Annotated[GmailAccount, Depends(get_current_gmail_account)]
CurrentOutlookAccount = Annotated[OutlookAccount, Depends(get_current_outlook_account)]
CurrentEmailAccount = Annotated[ConnectedAccount, Depends(get_current_email_account)]
AllConnectedAccounts = Annotated[list[ConnectedAccount], Depends(get_all_connected_accounts)]
AccountContext = Annotated[list[ConnectedAccount], Depends(resolve_account_context)]
