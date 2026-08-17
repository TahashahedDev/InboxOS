"""
Auth API routes.

Gmail:
  GET  /api/v1/auth/google           → Build Google consent URL
  GET  /api/v1/auth/callback         → Handle Google OAuth callback
  GET  /api/v1/auth/outlook          → Build Microsoft consent URL
  DELETE /api/v1/auth/gmail/disconnect → Revoke Gmail access

Outlook (callback registered at root — no /api/v1 prefix):
  GET  /auth/outlook/callback        → Handle Microsoft OAuth callback

Shared:
  POST /api/v1/auth/refresh          → Rotate refresh token
  POST /api/v1/auth/logout           → Revoke refresh token
  GET  /api/v1/auth/me               → Current user + connected accounts
  DELETE /api/v1/auth/outlook/disconnect → Revoke Outlook access
"""

import structlog
from fastapi import APIRouter, Cookie, HTTPException, Query, Response
from fastapi.responses import RedirectResponse

from app.auth.dependencies import CurrentUser
from app.auth.outlook_service import outlook_auth_service
from app.auth.repository import gmail_account_repo, outlook_account_repo
from app.auth.schemas import (
    AuthURLResponse,
    ConnectedAccountOut,
    GmailAccountOut,
    MeResponse,
    OutlookAccountOut,
    UserOut,
)
from app.auth.service import auth_service
from app.config import get_settings
from app.dependencies import DBSession

router = APIRouter(prefix="/auth", tags=["auth"])

# Separate router for Microsoft callback — mounted WITHOUT /api/v1 prefix in main.py
# so the route matches the Azure redirect URI: http://localhost:8000/auth/outlook/callback
outlook_callback_router = APIRouter(tags=["auth"])

logger = structlog.get_logger(__name__)


def _cookie_opts() -> dict:
    settings = get_settings()
    return {
        "httponly": True,
        "samesite": "lax",
        "secure": settings.APP_ENV == "production",
        "path": "/",
    }


# ---------------------------------------------------------------------------
# Google OAuth
# ---------------------------------------------------------------------------


@router.get(
    "/google",
    response_model=AuthURLResponse,
    summary="Get Google OAuth URL",
    description=(
        "Generates a Google OAuth 2.0 consent URL and sets a CSRF state cookie. "
        "The frontend should redirect the user to the returned URL. "
        "Google will redirect back to `/api/v1/auth/callback` after consent."
    ),
    responses={
        503: {"description": "GOOGLE_CLIENT_ID not configured in environment"},
    },
)
async def get_auth_url(response: Response) -> AuthURLResponse:
    settings = get_settings()
    if not settings.GOOGLE_CLIENT_ID:
        raise HTTPException(
            status_code=503,
            detail={
                "error": {
                    "code": "OAUTH_NOT_CONFIGURED",
                    "message": (
                        "Google OAuth credentials are not configured. "
                        "Add GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET to backend/.env "
                        "and restart the server."
                    ),
                }
            },
        )

    auth_url, state_cookie = auth_service.build_authorization_url()

    response.set_cookie(
        key="oauth_state",
        value=state_cookie,
        max_age=600,
        **_cookie_opts(),
    )
    return AuthURLResponse(url=auth_url)


@router.get(
    "/callback",
    summary="OAuth callback (Google redirects here)",
    description=(
        "Handles Google OAuth redirect. Exchanges the authorization code for tokens, "
        "upserts the user and GmailAccount, then redirects to the frontend dashboard with "
        "`inboxos_token` (15 min) and `inboxos_refresh` (7 day) httponly cookies set. "
        "On error, redirects to `/auth/error?reason=<code>`. "
        "This endpoint is not meant to be called directly — it is the OAuth redirect target."
    ),
    responses={
        302: {"description": "Redirect to frontend dashboard on success, /auth/error on failure"},
    },
)
async def auth_callback(
    response: Response,
    db: DBSession,
    code: str | None = Query(default=None),
    state: str | None = Query(default=None),
    error: str | None = Query(default=None),
    oauth_state: str | None = Cookie(default=None),
) -> Response:
    settings = get_settings()
    frontend = settings.ALLOWED_ORIGINS[0]

    if error:
        logger.warning("auth.callback_google_error", error=error)
        return RedirectResponse(f"{frontend}/auth/error?reason={error}")

    if not code or not state:
        logger.warning("auth.callback_missing_params")
        return RedirectResponse(f"{frontend}/auth/error?reason=missing_params")

    if oauth_state is None:
        logger.warning("auth.missing_state_cookie")
        return RedirectResponse(f"{frontend}/auth/error?reason=missing_state")

    try:
        user, gmail_account, access_jwt, raw_refresh = await auth_service.handle_callback(
            db=db,
            code=code,
            state=state,
            state_cookie_token=oauth_state,
        )
    except Exception as exc:
        from app.core.exceptions import InboxOSError

        if isinstance(exc, InboxOSError):
            reason = exc.error_code.lower()
            logger.warning("auth.callback_failed", error_code=exc.error_code)
        else:
            reason = "internal_error"
            logger.exception("auth.callback_unhandled_error")
        return RedirectResponse(f"{frontend}/auth/error?reason={reason}", status_code=302)

    redirect = RedirectResponse(f"{frontend}/dashboard", status_code=302)
    redirect.delete_cookie("oauth_state", path="/")
    redirect.set_cookie(
        key="inboxos_token",
        value=access_jwt,
        max_age=settings.JWT_ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        **_cookie_opts(),
    )
    redirect.set_cookie(
        key="inboxos_refresh",
        value=raw_refresh,
        max_age=settings.JWT_REFRESH_TOKEN_EXPIRE_DAYS * 86400,
        **_cookie_opts(),
    )
    logger.info("auth.login_success", user_id=str(user.id))
    return redirect


# ---------------------------------------------------------------------------
# Outlook OAuth
# ---------------------------------------------------------------------------


@router.get(
    "/outlook",
    response_model=AuthURLResponse,
    summary="Get Microsoft Outlook OAuth URL",
    description=(
        "Generates a Microsoft OAuth 2.0 consent URL and sets a CSRF state cookie. "
        "The frontend should redirect the user to the returned URL. "
        "Microsoft redirects back to `/auth/outlook/callback` (no `/api/v1` prefix) after consent."
    ),
    responses={
        503: {"description": "OUTLOOK_CLIENT_ID not configured in environment"},
    },
)
async def get_outlook_auth_url(response: Response) -> AuthURLResponse:
    settings = get_settings()
    if not settings.OUTLOOK_CLIENT_ID:
        raise HTTPException(
            status_code=503,
            detail={
                "error": {
                    "code": "OUTLOOK_NOT_CONFIGURED",
                    "message": (
                        "Outlook OAuth credentials are not configured. "
                        "Add OUTLOOK_CLIENT_ID and OUTLOOK_CLIENT_SECRET to backend/.env."
                    ),
                }
            },
        )

    auth_url, state_cookie = outlook_auth_service.build_authorization_url()

    response.set_cookie(
        key="outlook_oauth_state",
        value=state_cookie,
        max_age=600,
        **_cookie_opts(),
    )
    return AuthURLResponse(url=auth_url)


@outlook_callback_router.get(
    "/auth/outlook/callback",
    summary="OAuth callback (Microsoft redirects here)",
)
async def outlook_auth_callback(
    response: Response,
    db: DBSession,
    code: str | None = Query(default=None),
    state: str | None = Query(default=None),
    error: str | None = Query(default=None),
    error_description: str | None = Query(default=None),
    outlook_oauth_state: str | None = Cookie(default=None),
) -> Response:
    settings = get_settings()
    frontend = settings.ALLOWED_ORIGINS[0]

    if error:
        logger.warning("outlook.auth.callback_error", error=error, desc=error_description)
        return RedirectResponse(f"{frontend}/auth/error?reason={error}")

    if not code or not state:
        logger.warning("outlook.auth.callback_missing_params")
        return RedirectResponse(f"{frontend}/auth/error?reason=missing_params")

    if outlook_oauth_state is None:
        logger.warning("outlook.auth.missing_state_cookie")
        return RedirectResponse(f"{frontend}/auth/error?reason=missing_state")

    try:
        user, outlook_account, access_jwt, raw_refresh = await outlook_auth_service.handle_callback(
            db=db,
            code=code,
            state=state,
            state_cookie_token=outlook_oauth_state,
        )
    except Exception as exc:
        from app.core.exceptions import InboxOSError

        if isinstance(exc, InboxOSError):
            reason = exc.error_code.lower()
            logger.warning("outlook.auth.callback_failed", error_code=exc.error_code)
        else:
            reason = "internal_error"
            logger.exception("outlook.auth.callback_unhandled_error")
        return RedirectResponse(f"{frontend}/auth/error?reason={reason}", status_code=302)

    redirect = RedirectResponse(f"{frontend}/dashboard", status_code=302)
    redirect.delete_cookie("outlook_oauth_state", path="/")
    redirect.set_cookie(
        key="inboxos_token",
        value=access_jwt,
        max_age=settings.JWT_ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        **_cookie_opts(),
    )
    redirect.set_cookie(
        key="inboxos_refresh",
        value=raw_refresh,
        max_age=settings.JWT_REFRESH_TOKEN_EXPIRE_DAYS * 86400,
        **_cookie_opts(),
    )
    logger.info("outlook.auth.login_success", user_id=str(user.id))
    return redirect


# ---------------------------------------------------------------------------
# Shared session management
# ---------------------------------------------------------------------------


@router.post(
    "/refresh",
    summary="Rotate session tokens",
    description=(
        "Exchanges the `inboxos_refresh` cookie for a new access token and refresh token. "
        "Both cookies are replaced with updated values. "
        "Call this when the frontend receives a 401 with `TOKEN_EXPIRED`. "
        "The old refresh token is invalidated after a successful rotation."
    ),
    responses={
        200: {"description": "New tokens set via cookies, returns `{status: ok}`"},
        401: {"description": "Missing or invalid refresh token"},
    },
)
async def refresh_session(
    response: Response,
    db: DBSession,
    inboxos_refresh: str | None = Cookie(default=None),
) -> dict:
    if inboxos_refresh is None:
        from app.core.exceptions import AuthError

        raise AuthError("NO_REFRESH_TOKEN", "No refresh token provided.")

    settings = get_settings()
    new_access_jwt, new_raw_refresh = await auth_service.refresh_session(db, inboxos_refresh)

    response.set_cookie(
        key="inboxos_token",
        value=new_access_jwt,
        max_age=settings.JWT_ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        **_cookie_opts(),
    )
    response.set_cookie(
        key="inboxos_refresh",
        value=new_raw_refresh,
        max_age=settings.JWT_REFRESH_TOKEN_EXPIRE_DAYS * 86400,
        **_cookie_opts(),
    )
    return {"status": "ok"}


@router.post(
    "/logout",
    summary="Revoke session and clear cookies",
    description=(
        "Revokes the current refresh token and clears `inboxos_token` and"
        " `inboxos_refresh` cookies. "
        "Safe to call even if already logged out — missing token is treated as a no-op."
    ),
    responses={
        200: {"description": "Returns `{status: ok}`"},
    },
)
async def logout(
    response: Response,
    db: DBSession,
    inboxos_refresh: str | None = Cookie(default=None),
) -> dict:
    if inboxos_refresh:
        await auth_service.logout(db, inboxos_refresh)

    response.delete_cookie("inboxos_token", path="/")
    response.delete_cookie("inboxos_refresh", path="/")
    logger.info("auth.logout")
    return {"status": "ok"}


@router.get(
    "/me",
    response_model=MeResponse,
    summary="Get current user and connected accounts",
    description=(
        "Returns the authenticated user's profile and any connected email accounts. "
        "`gmail_account` is null if not connected; `outlook_account` is null if not connected. "
        "Use this on page load to determine which provider(s) are active."
    ),
    responses={
        401: {"description": "Not authenticated"},
    },
)
async def me(user: CurrentUser, db: DBSession) -> MeResponse:
    gmail_account = await gmail_account_repo.get_active_by_user_id(db, user.id)
    outlook_account = await outlook_account_repo.get_active_by_user_id(db, user.id)
    accounts: list[ConnectedAccountOut] = []
    if gmail_account:
        accounts.append(
            ConnectedAccountOut(
                id=gmail_account.id,
                provider="gmail",
                email=gmail_account.email,
                display_name=gmail_account.display_name,
            )
        )
    if outlook_account:
        accounts.append(
            ConnectedAccountOut(
                id=outlook_account.id,
                provider="outlook",
                email=outlook_account.email,
                display_name=outlook_account.display_name,
            )
        )
    return MeResponse(
        user=UserOut.model_validate(user),
        gmail_account=(GmailAccountOut.model_validate(gmail_account) if gmail_account else None),
        outlook_account=(
            OutlookAccountOut.model_validate(outlook_account) if outlook_account else None
        ),
        accounts=accounts,
    )


@router.delete(
    "/gmail/disconnect",
    summary="Disconnect Gmail account",
    description=(
        "Revokes InboxOS's Gmail OAuth access and marks the Gmail account as inactive. "
        "Emails already synced remain in the database. "
        "Safe to call if Gmail is not connected — returns `{status: ok}` either way."
    ),
    responses={
        200: {"description": "Returns `{status: ok}`"},
        401: {"description": "Not authenticated"},
    },
)
async def disconnect_gmail(user: CurrentUser, db: DBSession) -> dict:
    gmail_account = await gmail_account_repo.get_active_by_user_id(db, user.id)
    if gmail_account:
        await auth_service.disconnect_gmail(db, gmail_account)
    return {"status": "ok"}


@router.delete(
    "/outlook/disconnect",
    summary="Disconnect Outlook account",
    description=(
        "Revokes InboxOS's Outlook OAuth access and marks the Outlook account as inactive. "
        "Emails already synced remain in the database. "
        "Safe to call if Outlook is not connected — returns `{status: ok}` either way."
    ),
    responses={
        200: {"description": "Returns `{status: ok}`"},
        401: {"description": "Not authenticated"},
    },
)
async def disconnect_outlook(user: CurrentUser, db: DBSession) -> dict:
    outlook_account = await outlook_account_repo.get_active_by_user_id(db, user.id)
    if outlook_account:
        await outlook_auth_service.disconnect_outlook(db, outlook_account)
    return {"status": "ok"}
