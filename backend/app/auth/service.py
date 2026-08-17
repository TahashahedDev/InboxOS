"""
AuthService — orchestrates the full Google OAuth 2.0 + PKCE flow.

Design:
- Build auth URL manually (full control over PKCE params, no black-box lib)
- Use httpx for async token exchange and refresh
- Use google.oauth2.credentials.Credentials for building the Gmail API client
- SELECT FOR UPDATE prevents concurrent token refresh races
- Catches `invalid_grant` explicitly (adopted from Inbox Zero) → marks token
  invalid and prompts reauth rather than silently failing
"""

import urllib.parse
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import httpx
import structlog
from google.oauth2.credentials import Credentials
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.models import GmailAccount, User
from app.auth.repository import (
    gmail_account_repo,
    oauth_token_repo,
    session_token_repo,
    user_repo,
)
from app.config import get_settings
from app.core.exceptions import AuthError, TokenRevokedError
from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_oauth_state_cookie,
    encode_oauth_state_cookie,
    generate_pkce_pair,
    generate_state_token,
    get_oauth_encryptor,
)

logger = structlog.get_logger(__name__)

# Gmail scopes required by InboxOS.
# gmail.modify covers read, label, move, archive, trash.
# Permanent delete requires the full mail.google.com scope — not requested here;
# that scope requires a separate explicit UX confirmation step.
GMAIL_SCOPES = [
    "openid",
    "https://www.googleapis.com/auth/userinfo.email",
    "https://www.googleapis.com/auth/userinfo.profile",
    "https://www.googleapis.com/auth/gmail.modify",
]

# Refresh buffer: proactively refresh if token expires within this window.
# 10 minutes adopted from Inbox Zero — prevents mid-flight API failures.
TOKEN_REFRESH_BUFFER_SECONDS = 600


@dataclass
class TokenData:
    access_token: str
    expires_in: int
    new_refresh_token: str | None = None
    id_token: str | None = None


@dataclass
class GoogleUserInfo:
    google_id: str
    email: str
    display_name: str | None
    avatar_url: str | None


class AuthService:
    def build_authorization_url(self) -> tuple[str, str]:
        """
        Build the Google consent URL.
        Returns (url, state_cookie_token).
        The caller must set state_cookie_token as an HttpOnly cookie so the
        code_verifier is available in the callback without server-side state.
        """
        settings = get_settings()
        code_verifier, code_challenge = generate_pkce_pair()
        state = generate_state_token()

        params = {
            "client_id": settings.GOOGLE_CLIENT_ID,
            "redirect_uri": settings.GOOGLE_REDIRECT_URI,
            "response_type": "code",
            "scope": " ".join(GMAIL_SCOPES),
            "state": state,
            "code_challenge": code_challenge,
            "code_challenge_method": "S256",
            "access_type": "offline",
            "prompt": "consent",  # always prompt → guarantees refresh token issuance
        }
        auth_url = (
            f"{settings.GOOGLE_OAUTH_BASE_URL}/o/oauth2/v2/auth?{urllib.parse.urlencode(params)}"
        )
        state_cookie = encode_oauth_state_cookie(state, code_verifier)
        logger.debug("auth.url_built", oauth_base=settings.GOOGLE_OAUTH_BASE_URL)
        return auth_url, state_cookie

    async def handle_callback(
        self,
        db: AsyncSession,
        code: str,
        state: str,
        state_cookie_token: str,
    ) -> tuple[User, GmailAccount, str, str]:
        """
        Validate state, exchange code for tokens, upsert user + account.
        Returns (user, gmail_account, access_jwt, raw_refresh_token).
        """
        logger.info("auth.callback_started")

        # 1. Validate CSRF state + PKCE verifier
        state_data = decode_oauth_state_cookie(state_cookie_token)
        if state_data.state != state:
            raise AuthError("STATE_MISMATCH", "OAuth state mismatch. Possible CSRF attack.")
        logger.info("auth.state_validated")

        # 2. Exchange authorization code + PKCE verifier for tokens
        token_data = await self._exchange_code(code, state_data.code_verifier)
        has_refresh = token_data.new_refresh_token is not None
        logger.info("auth.token_exchanged", has_refresh_token=has_refresh)

        # 3. Fetch Google user profile
        user_info = await self._get_userinfo(token_data.access_token)
        logger.info("auth.profile_loaded", email=user_info.email)

        # 4. Upsert user and Gmail account in a single transaction
        try:
            user = await user_repo.upsert_from_google(
                db,
                google_id=user_info.google_id,
                email=user_info.email,
                display_name=user_info.display_name,
                avatar_url=user_info.avatar_url,
            )
            logger.info("auth.user_saved", user_id=str(user.id))

            gmail_account = await gmail_account_repo.upsert_from_google(
                db,
                user_id=user.id,
                google_id=user_info.google_id,
                email=user_info.email,
                display_name=user_info.display_name,
                avatar_url=user_info.avatar_url,
            )
            logger.info("auth.account_saved", account_id=str(gmail_account.id))

            # 5. Encrypt and store tokens
            encryptor = get_oauth_encryptor()
            expires_at = datetime.now(UTC) + timedelta(seconds=token_data.expires_in)
            await oauth_token_repo.upsert(
                db,
                account_id=gmail_account.id,
                access_token_enc=encryptor.encrypt(token_data.access_token),
                refresh_token_enc=(
                    encryptor.encrypt(token_data.new_refresh_token)
                    if token_data.new_refresh_token
                    else None
                ),
                token_expiry=expires_at,
                scopes=GMAIL_SCOPES,
            )
            logger.info("auth.tokens_stored")

            # 6. Issue InboxOS session tokens
            settings = get_settings()
            access_jwt = create_access_token(str(user.id))
            raw_refresh, refresh_hash = create_refresh_token()
            await session_token_repo.create(
                db,
                user_id=user.id,
                token_hash=refresh_hash,
                expires_at=datetime.now(UTC)
                + timedelta(days=settings.JWT_REFRESH_TOKEN_EXPIRE_DAYS),
            )
            logger.info("auth.session_created")

            await db.commit()
        except Exception as exc:
            await db.rollback()
            logger.exception("auth.db_error", email=user_info.email)
            raise AuthError(
                "DB_ERROR",
                "Failed to save account. Please try again.",
            ) from exc

        logger.info("auth.callback_success", user_id=str(user.id), email=user_info.email)
        return user, gmail_account, access_jwt, raw_refresh

    async def refresh_session(self, db: AsyncSession, raw_refresh_token: str) -> tuple[str, str]:
        """
        Exchange a valid refresh token for a new access JWT + new refresh token.
        Returns (new_access_jwt, new_raw_refresh_token).
        Old refresh token is revoked (rotation).
        """
        from app.core.security import hash_token

        token_hash = hash_token(raw_refresh_token)
        session = await session_token_repo.get_valid_by_hash(db, token_hash)
        if session is None:
            raise AuthError("INVALID_REFRESH_TOKEN", "Refresh token is invalid or expired.")

        # Rotate: revoke old, issue new
        await session_token_repo.revoke(db, token_hash)

        settings = get_settings()
        new_access_jwt = create_access_token(str(session.user_id))
        new_raw, new_hash = create_refresh_token()
        await session_token_repo.create(
            db,
            user_id=session.user_id,
            token_hash=new_hash,
            expires_at=datetime.now(UTC) + timedelta(days=settings.JWT_REFRESH_TOKEN_EXPIRE_DAYS),
        )
        await db.commit()
        return new_access_jwt, new_raw

    async def get_valid_credentials(
        self, db: AsyncSession, gmail_account: GmailAccount
    ) -> Credentials:
        """
        Return valid Google OAuth credentials for calling the Gmail API.
        Uses SELECT FOR UPDATE to prevent concurrent refresh races.
        Adopts Inbox Zero's `invalid_grant` catch pattern.
        """
        settings = get_settings()
        encryptor = get_oauth_encryptor()

        # Lock the token row for this account
        token = await oauth_token_repo.get_by_account_id_for_update(db, gmail_account.id)
        if token is None or not token.is_valid:
            raise TokenRevokedError()

        if token.is_expired(TOKEN_REFRESH_BUFFER_SECONDS):
            if token.refresh_token_enc is None:
                await oauth_token_repo.mark_invalid(db, gmail_account.id)
                await db.commit()
                raise TokenRevokedError()

            raw_refresh = encryptor.decrypt(token.refresh_token_enc)
            try:
                refreshed = await self._refresh_google_token(raw_refresh)
            except TokenRevokedError:
                await oauth_token_repo.mark_invalid(db, gmail_account.id)
                await db.commit()
                raise

            token.access_token_enc = encryptor.encrypt(refreshed.access_token)
            if refreshed.new_refresh_token:
                # Google may rotate the refresh token — always save the latest
                token.refresh_token_enc = encryptor.encrypt(refreshed.new_refresh_token)
            token.token_expiry = datetime.now(UTC) + timedelta(seconds=refreshed.expires_in)
            token.last_refreshed_at = datetime.now(UTC)
            await db.commit()
            logger.info("auth.token_refreshed", account_id=str(gmail_account.id))

        access_token = encryptor.decrypt(token.access_token_enc)
        refresh_token = (
            encryptor.decrypt(token.refresh_token_enc) if token.refresh_token_enc else None
        )

        # Pass expiry as naive UTC — google.auth._helpers.utcnow() returns naive UTC,
        # so a timezone-aware expiry would fail the comparison inside the library.
        expiry = None
        if token.token_expiry is not None:
            expiry = token.token_expiry.replace(tzinfo=None)

        return Credentials(
            token=access_token,
            refresh_token=refresh_token,
            token_uri=settings.GOOGLE_TOKEN_URI,
            client_id=settings.GOOGLE_CLIENT_ID,
            client_secret=settings.GOOGLE_CLIENT_SECRET.get_secret_value(),
            scopes=token.scopes,
            expiry=expiry,
        )

    async def logout(self, db: AsyncSession, raw_refresh_token: str) -> None:
        """Revoke the session refresh token. Does not revoke Google OAuth tokens."""
        from app.core.security import hash_token

        token_hash = hash_token(raw_refresh_token)
        await session_token_repo.revoke(db, token_hash)
        await db.commit()

    async def disconnect_gmail(self, db: AsyncSession, gmail_account: GmailAccount) -> None:
        """
        Revoke the Google OAuth token and deactivate the Gmail account.
        After this, the user must re-authorize to use Gmail features.
        """
        encryptor = get_oauth_encryptor()
        token = await oauth_token_repo.get_by_account_id(db, gmail_account.id)

        if token and token.is_valid:
            try:
                # Best-effort: revoke at Google's token endpoint
                raw_token = encryptor.decrypt(token.access_token_enc)
                await self._revoke_google_token(raw_token)
            except Exception:
                logger.warning("auth.revoke_failed", account_id=str(gmail_account.id))

            await oauth_token_repo.mark_invalid(db, gmail_account.id)

        gmail_account.is_active = False
        await db.commit()
        logger.info("auth.gmail_disconnected", account_id=str(gmail_account.id))

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    async def _exchange_code(self, code: str, code_verifier: str) -> TokenData:
        settings = get_settings()
        async with httpx.AsyncClient() as client:
            resp = await client.post(
                settings.GOOGLE_TOKEN_URI,
                data={
                    "client_id": settings.GOOGLE_CLIENT_ID,
                    "client_secret": settings.GOOGLE_CLIENT_SECRET.get_secret_value(),
                    "code": code,
                    "code_verifier": code_verifier,
                    "grant_type": "authorization_code",
                    "redirect_uri": settings.GOOGLE_REDIRECT_URI,
                },
                timeout=30,
            )
            if not resp.is_success:
                try:
                    body = resp.json()
                except Exception:
                    body = resp.text
                logger.error(
                    "auth.code_exchange_failed",
                    status=resp.status_code,
                    error=body,
                    redirect_uri=settings.GOOGLE_REDIRECT_URI,
                    token_uri=settings.GOOGLE_TOKEN_URI,
                )
                raise AuthError("TOKEN_EXCHANGE_FAILED", "Failed to exchange authorization code.")
            data = resp.json()

        return TokenData(
            access_token=data["access_token"],
            expires_in=data.get("expires_in", 3600),
            new_refresh_token=data.get("refresh_token"),
            id_token=data.get("id_token"),
        )

    async def _refresh_google_token(self, refresh_token: str) -> TokenData:
        settings = get_settings()
        async with httpx.AsyncClient() as client:
            resp = await client.post(
                settings.GOOGLE_TOKEN_URI,
                data={
                    "client_id": settings.GOOGLE_CLIENT_ID,
                    "client_secret": settings.GOOGLE_CLIENT_SECRET.get_secret_value(),
                    "refresh_token": refresh_token,
                    "grant_type": "refresh_token",
                },
                timeout=30,
            )
            if resp.status_code == 400:
                body = resp.json()
                if body.get("error") == "invalid_grant":
                    # Refresh token revoked or expired — user must re-authorize
                    raise TokenRevokedError()
            resp.raise_for_status()
            data = resp.json()

        return TokenData(
            access_token=data["access_token"],
            expires_in=data.get("expires_in", 3600),
            new_refresh_token=data.get("refresh_token"),
        )

    async def _get_userinfo(self, access_token: str) -> GoogleUserInfo:
        settings = get_settings()
        async with httpx.AsyncClient() as client:
            resp = await client.get(
                f"{settings.GMAIL_API_BASE_URL}/oauth2/v2/userinfo",
                headers={"Authorization": f"Bearer {access_token}"},
                timeout=15,
            )
            if not resp.is_success:
                try:
                    body = resp.json()
                except Exception:
                    body = resp.text
                logger.error("auth.userinfo_failed", status=resp.status_code, error=body)
                raise AuthError("USERINFO_FAILED", "Failed to retrieve Google user profile.")
            data = resp.json()

        return GoogleUserInfo(
            google_id=data["id"],
            email=data["email"],
            display_name=data.get("name"),
            avatar_url=data.get("picture"),
        )

    async def _revoke_google_token(self, token: str) -> None:
        settings = get_settings()
        async with httpx.AsyncClient() as client:
            await client.post(
                settings.GOOGLE_REVOKE_URI,
                params={"token": token},
                timeout=10,
            )


auth_service = AuthService()
