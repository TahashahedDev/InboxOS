from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

import structlog
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text

from app.accounts.router import router as accounts_router
from app.ai.router import router as ai_router
from app.api.v1 import health
from app.auth.router import outlook_callback_router
from app.auth.router import router as auth_router
from app.config import get_settings
from app.core.exceptions import (
    InboxOSError,
    inboxos_exception_handler,
    unhandled_exception_handler,
)
from app.core.logging import configure_logging
from app.core.middleware import RequestIDMiddleware
from app.db.session import engine
from app.emails.router import router as emails_router
from app.gmail.router import router as gmail_router
from app.outlook.router import router as outlook_router
from app.rules.router import router as rules_router
from app.sync.router import router as sync_router

settings = get_settings()
_startup_logger = structlog.get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    configure_logging(debug=settings.DEBUG)

    # ── DB connectivity check ────────────────────────────────────────────────
    db_ok = False
    try:
        from app.db.session import AsyncSessionLocal

        async with AsyncSessionLocal() as _db:
            await _db.execute(text("SELECT 1"))
        db_ok = True
    except Exception:
        _startup_logger.exception("startup.db_check_failed")

    # ── Startup banner ───────────────────────────────────────────────────────
    gmail_ok = bool(settings.GOOGLE_CLIENT_ID)
    outlook_ok = bool(settings.OUTLOOK_CLIENT_ID)
    ollama_ok = bool(settings.OLLAMA_BASE_URL)

    db_icon = "✓" if db_ok else "✗"
    gmail_label = "configured" if gmail_ok else "not configured"
    outlook_label = "configured" if outlook_ok else "not configured"
    ollama_label = "configured" if ollama_ok else "not configured"

    print("")
    print("────────────────────────────────────────")
    print("   InboxOS v1.0.0")
    print(f"   Environment: {settings.APP_ENV}")
    print("────────────────────────────────────────")
    gmail_icon = "✓" if gmail_ok else "✗"
    outlook_icon = "✓" if outlook_ok else "~"
    ollama_icon = "✓" if ollama_ok else "~"
    print(f"   {db_icon} PostgreSQL      {'connected' if db_ok else 'ERROR — check DATABASE_URL'}")
    print(f"   {gmail_icon} Gmail OAuth     ({gmail_label})")
    print(f"   {outlook_icon} Outlook OAuth   ({outlook_label})")
    print(f"   {ollama_icon} AI (Ollama)     ({ollama_label})")
    print("────────────────────────────────────────")
    print("   API:      http://localhost:8000")
    if settings.DEBUG:
        print("   Docs:     http://localhost:8000/docs")
    print("   Health:   http://localhost:8000/health")
    print("────────────────────────────────────────")
    print("")

    _startup_logger.info(
        "startup.config_loaded",
        google_configured=gmail_ok,
        outlook_configured=outlook_ok,
        debug=settings.DEBUG,
    )

    await _cleanup_stale_jobs()
    yield
    await engine.dispose()


async def _cleanup_stale_jobs() -> None:
    from sqlalchemy import update

    from app.db.session import AsyncSessionLocal
    from app.emails.models import SyncJob

    try:
        async with AsyncSessionLocal() as db:
            result = await db.execute(
                update(SyncJob)
                .where(SyncJob.status.in_(["pending", "running"]))
                .values(status="failed", error_message="Backend restarted — sync interrupted")
            )
            count = result.rowcount
            await db.commit()
            if count:
                _startup_logger.warning("startup.stale_jobs_cleared", count=count)
    except Exception:
        _startup_logger.exception("startup.stale_jobs_cleanup_error")


def create_app() -> FastAPI:
    app = FastAPI(
        title="InboxOS API",
        description=(
            "InboxOS is an AI-powered email management API supporting Gmail and Microsoft Outlook. "
            "It provides email sync, search, bulk actions, AI summarization, label management, "
            "automation rules, and OAuth for both providers.\n\n"
            "**Authentication:** All endpoints (except `/health`, `/ready`, `/live`, `/metrics`) "
            "require a valid session cookie (`inboxos_token`). "
            "Obtain one via the OAuth flow at `GET /api/v1/auth/google` "
            "or `GET /api/v1/auth/outlook`."
        ),
        version="1.0.0",
        contact={"name": "InboxOS", "url": "https://github.com/TahashahedDev/InboxOS"},
        license_info={
            "name": "Proprietary",
            "url": "https://github.com/TahashahedDev/InboxOS/blob/main/LICENSE",
        },
        docs_url="/docs" if settings.DEBUG else None,
        redoc_url=None,
        lifespan=lifespan,
    )

    # Middleware — order matters: RequestID must be outermost so every
    # response (including CORS preflight) carries the request ID header.
    app.add_middleware(RequestIDMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.ALLOWED_ORIGINS,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # Exception handlers
    app.add_exception_handler(InboxOSError, inboxos_exception_handler)  # type: ignore[arg-type]  # noqa: PGH003
    app.add_exception_handler(Exception, unhandled_exception_handler)  # type: ignore[arg-type]  # noqa: PGH003

    # Health endpoints at root — load balancers and k8s probes
    # expect /health and /ready without any prefix.
    app.include_router(health.router)

    # Microsoft OAuth callback at root — Azure redirect URI is
    # http://localhost:8000/auth/outlook/callback (no /api/v1 prefix).
    app.include_router(outlook_callback_router)

    api_prefix = "/api/v1"
    app.include_router(auth_router, prefix=api_prefix)
    app.include_router(accounts_router, prefix=api_prefix)
    app.include_router(gmail_router, prefix=api_prefix)
    app.include_router(emails_router, prefix=api_prefix)
    app.include_router(rules_router, prefix=api_prefix)
    app.include_router(sync_router, prefix=api_prefix)
    app.include_router(ai_router, prefix=api_prefix)
    app.include_router(outlook_router, prefix=api_prefix)

    return app


app = create_app()
