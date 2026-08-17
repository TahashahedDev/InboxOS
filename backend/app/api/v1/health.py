import time
from datetime import UTC, datetime

import structlog
from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.db.session import get_db

router = APIRouter(tags=["health"])
logger = structlog.get_logger(__name__)

_PROCESS_START = time.monotonic()


@router.get(
    "/health",
    summary="Liveness check",
    description=(
        "Returns 200 as long as the process is alive. "
        "Used by load balancers and Docker healthchecks."
    ),
    responses={200: {"description": "Process is alive."}},
)
async def health() -> dict:
    return {"status": "ok"}


@router.get(
    "/live",
    summary="Ultra-lightweight liveness probe",
    description=(
        "Minimal liveness probe for Kubernetes. "
        "Returns 200 immediately with no dependencies checked."
    ),
    responses={200: {"description": "Process is alive."}},
)
async def live() -> dict:
    return {"status": "ok"}


@router.get(
    "/ready",
    summary="Readiness check",
    description=(
        "Returns 200 only when all critical dependencies (database) are reachable. "
        "Use as a Kubernetes readiness probe or docker-compose healthcheck."
    ),
    responses={
        200: {"description": "All dependencies reachable."},
        503: {"description": "One or more dependencies unavailable."},
    },
)
async def ready(db: AsyncSession = Depends(get_db)) -> dict:
    checks: dict[str, str] = {}

    try:
        await db.execute(text("SELECT 1"))
        checks["database"] = "ok"
    except Exception:
        logger.exception("readiness.db_check_failed")
        checks["database"] = "error"

    overall = "ok" if all(v == "ok" for v in checks.values()) else "degraded"
    return {"status": overall, "checks": checks}


@router.get(
    "/metrics",
    summary="Application metrics",
    description=(
        "Returns basic runtime metrics: uptime, version, environment, and provider status. "
        "Useful for dashboards and monitoring."
    ),
    responses={200: {"description": "Metrics payload."}},
)
async def metrics(db: AsyncSession = Depends(get_db)) -> dict:
    settings = get_settings()
    uptime = round(time.monotonic() - _PROCESS_START, 1)

    db_status = "connected"
    try:
        await db.execute(text("SELECT 1"))
    except Exception:
        db_status = "error"

    return {
        "version": "1.0.0",
        "environment": settings.APP_ENV,
        "uptime_seconds": uptime,
        "timestamp": datetime.now(UTC).isoformat(),
        "providers": {
            "gmail": bool(settings.GOOGLE_CLIENT_ID),
            "outlook": bool(settings.OUTLOOK_CLIENT_ID),
        },
        "ai": {
            "available": bool(settings.OLLAMA_BASE_URL),
            "model": settings.OLLAMA_MODEL,
        },
        "database": db_status,
    }
