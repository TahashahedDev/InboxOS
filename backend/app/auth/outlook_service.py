"""
OutlookAuthService — Microsoft OAuth 2.0 flow for Outlook / Microsoft Graph.

Design:
- Client credentials (client_id + client_secret + state for CSRF)
- httpx for all HTTP calls (native async — no thread pool needed)
- Same 3-tier Fernet encryption as Gmail tokens
- SELECT FOR UPDATE for token refresh race prevention
"""

import urllib.parse
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import httpx
import structlog
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.models import OutlookAccount, User
from app.auth.repository import (
    outlook_account_repo,
    outlook_oauth_token_repo,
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

OUTLOOK_SCOPES = [
    "openid",
    "profile",
    "email",
    "offline_access",
    "Mail.ReadWrite",
    "Mail.Send",
    "User.Read",
]

TOKEN_REFRESH_BUFFER_SECONDS = 600


@dataclass
class MicrosoftTokenData:
    access_token: str
    expires_in: int
    new_refresh_token: str | None = None
    id_token: str | None = None


@dataclass
class MicrosoftUserInfo:
    microsoft_id: str
    email: str
    display_name: str | None
    avatar_url: str | None


class OutlookAuthService:
    def build_authorization_url(self) -> tuple[str, str]:
        """
        Build the Microsoft consent URL.
        Returns (url, state_cookie_token).
        """
        settings = get_settings()
        code_verifier, code_challenge = generate_pkce_pair()
        state = generate_state_token()

        params = {
            "client_id": settings.OUTLOOK_CLIENT_ID,
            "redirect_uri": settings.OUTLOOK_REDIRECT_URI,
            "response_type": "code",
            "scope": " ".join(OUTLOOK_SCOPES),
            "state": state,
            "code_challenge": code_challenge,
            "code_challenge_method": "S256",
            "response_mode": "query",
        }
        auth_url = f"{settings.microsoft_auth_url}?{urllib.parse.urlencode(params)}"
        state_cookie = encode_oauth_state_cookie(state, code_verifier)
        logger.debug("outlook.auth.url_built")
        return auth_url, state_cookie

    async def handle_callback(
        self,
        db: AsyncSession,
        code: str,
        state: str,
        state_cookie_token: str,
    ) -> tuple[User, OutlookAccount, str, str]:
        """
        Validate state, exchange code for tokens, upsert user + account.
        Returns (user, outlook_account, access_jwt, raw_refresh_token).
        """
        logger.info("outlook.auth.callback_started")

        state_data = decode_oauth_state_cookie(state_cookie_token)
        if state_data.state != state:
            raise AuthError("STATE_MISMATCH", "OAuth state mismatch. Possible CSRF attack.")

        token_data = await self._exchange_code(code, state_data.code_verifier)
        logger.info(
            "outlook.auth.token_exchanged",
            has_refresh=token_data.new_refresh_token is not None,
        )

        user_info = await self._get_userinfo(token_data.access_token)
        logger.info("outlook.auth.profile_loaded", email=user_info.email)

        try:
            user = await user_repo.upsert_from_microsoft(
                db,
                microsoft_id=user_info.microsoft_id,
                email=user_info.email,
                display_name=user_info.display_name,
                avatar_url=user_info.avatar_url,
            )

            outlook_account = await outlook_account_repo.upsert_from_microsoft(
                db,
                user_id=user.id,
                microsoft_id=user_info.microsoft_id,
                email=user_info.email,
                display_name=user_info.display_name,
                avatar_url=user_info.avatar_url,
            )

            encryptor = get_oauth_encryptor()
            expires_at = datetime.now(UTC) + timedelta(seconds=token_data.expires_in)
            await outlook_oauth_token_repo.upsert(
                db,
                account_id=outlook_account.id,
                access_token_enc=encryptor.encrypt(token_data.access_token),
                refresh_token_enc=(
                    encryptor.encrypt(token_data.new_refresh_token)
                    if token_data.new_refresh_token
                    else None
                ),
                token_expiry=expires_at,
                scopes=OUTLOOK_SCOPES,
            )

            settings = get_settings()
            access_jwt = create_access_token(str(user.id))
            raw_refresh, refresh_hash = create_refresh_token()
            await session_token_repo.create(
                db,
                user_id=user.id,
                token_hash=refresh_hash,
                expires_at=(
                    datetime.now(UTC) + timedelta(days=settings.JWT_REFRESH_TOKEN_EXPIRE_DAYS)
                ),
            )

            await db.commit()

        except Exception as exc:
            await db.rollback()
            logger.exception("outlook.auth.db_error", email=user_info.email)
            raise AuthError("DB_ERROR", "Failed to save account. Please try again.") from exc

        logger.info("outlook.auth.callback_success", user_id=str(user.id))
        return user, outlook_account, access_jwt, raw_refresh

    async def get_valid_access_token(
        self, db: AsyncSession, outlook_account: OutlookAccount
    ) -> str:
        """
        Return a valid access token for calling Microsoft Graph.
        Refreshes proactively if within TOKEN_REFRESH_BUFFER_SECONDS of expiry.
        """
        encryptor = get_oauth_encryptor()

        token = await outlook_oauth_token_repo.get_by_account_id_for_update(db, outlook_account.id)
        if token is None or not token.is_valid:
            raise TokenRevokedError()

        if token.is_expired(TOKEN_REFRESH_BUFFER_SECONDS):
            if token.refresh_token_enc is None:
                await outlook_oauth_token_repo.mark_invalid(db, outlook_account.id)
                await db.commit()
                raise TokenRevokedError()

            raw_refresh = encryptor.decrypt(token.refresh_token_enc)
            try:
                refreshed = await self._refresh_token(raw_refresh)
            except TokenRevokedError:
                await outlook_oauth_token_repo.mark_invalid(db, outlook_account.id)
                await db.commit()
                raise

            token.access_token_enc = encryptor.encrypt(refreshed.access_token)
            if refreshed.new_refresh_token:
                token.refresh_token_enc = encryptor.encrypt(refreshed.new_refresh_token)
            token.token_expiry = datetime.now(UTC) + timedelta(seconds=refreshed.expires_in)
            token.last_refreshed_at = datetime.now(UTC)
            await db.commit()
            logger.info("outlook.auth.token_refreshed", account_id=str(outlook_account.id))

        return encryptor.decrypt(token.access_token_enc)

    async def disconnect_outlook(self, db: AsyncSession, outlook_account: OutlookAccount) -> None:
        token = await outlook_oauth_token_repo.get_by_account_id(db, outlook_account.id)
        if token and token.is_valid:
            await outlook_oauth_token_repo.mark_invalid(db, outlook_account.id)

        outlook_account.is_active = False
        await db.commit()
        logger.info("outlook.auth.disconnected", account_id=str(outlook_account.id))

    async def _exchange_code(self, code: str, code_verifier: str) -> MicrosoftTokenData:
        settings = get_settings()
        async with httpx.AsyncClient() as client:
            resp = await client.post(
                settings.microsoft_token_uri,
                data={
                    "client_id": settings.OUTLOOK_CLIENT_ID,
                    "client_secret": settings.OUTLOOK_CLIENT_SECRET.get_secret_value(),
                    "code": code,
                    "code_verifier": code_verifier,
                    "grant_type": "authorization_code",
                    "redirect_uri": settings.OUTLOOK_REDIRECT_URI,
                    "scope": " ".join(OUTLOOK_SCOPES),
                },
                timeout=30,
            )
            if not resp.is_success:
                try:
                    body = resp.json()
                except Exception:
                    body = resp.text
                logger.error(
                    "outlook.auth.code_exchange_failed",
                    status=resp.status_code,
                    error=body,
                )
                raise AuthError("TOKEN_EXCHANGE_FAILED", "Failed to exchange authorization code.")
            data = resp.json()

        return MicrosoftTokenData(
            access_token=data["access_token"],
            expires_in=data.get("expires_in", 3600),
            new_refresh_token=data.get("refresh_token"),
            id_token=data.get("id_token"),
        )

    async def _refresh_token(self, refresh_token: str) -> MicrosoftTokenData:
        settings = get_settings()
        async with httpx.AsyncClient() as client:
            resp = await client.post(
                settings.microsoft_token_uri,
                data={
                    "client_id": settings.OUTLOOK_CLIENT_ID,
                    "client_secret": settings.OUTLOOK_CLIENT_SECRET.get_secret_value(),
                    "refresh_token": refresh_token,
                    "grant_type": "refresh_token",
                    "scope": " ".join(OUTLOOK_SCOPES),
                },
                timeout=30,
            )
            if resp.status_code in (400, 401):
                body = resp.json()
                err = body.get("error", "")
                if err in ("invalid_grant", "interaction_required"):
                    raise TokenRevokedError()
            resp.raise_for_status()
            data = resp.json()

        return MicrosoftTokenData(
            access_token=data["access_token"],
            expires_in=data.get("expires_in", 3600),
            new_refresh_token=data.get("refresh_token"),
        )

    async def _get_userinfo(self, access_token: str) -> MicrosoftUserInfo:
        settings = get_settings()
        async with httpx.AsyncClient() as client:
            resp = await client.get(
                f"{settings.MICROSOFT_GRAPH_BASE_URL}/me",
                headers={"Authorization": f"Bearer {access_token}"},
                params={"$select": "id,displayName,mail,userPrincipalName"},
                timeout=15,
            )
            if not resp.is_success:
                logger.error("outlook.auth.userinfo_failed", status=resp.status_code)
                raise AuthError("USERINFO_FAILED", "Failed to retrieve Microsoft user profile.")
            data = resp.json()

        email = data.get("mail") or data.get("userPrincipalName") or ""
        return MicrosoftUserInfo(
            microsoft_id=data["id"],
            email=email.lower(),
            display_name=data.get("displayName"),
            avatar_url=None,  # photo requires separate API call
        )


outlook_auth_service = OutlookAuthService()
