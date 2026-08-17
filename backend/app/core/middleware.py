import time
import uuid
from collections import defaultdict

import structlog
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse, Response

from app.config import get_settings

logger = structlog.get_logger(__name__)

# Paths excluded from request logging to keep health-check noise out of logs
_SILENT_PATHS = frozenset({"/health", "/ready"})

# Auth endpoints that need IP-based rate limiting to prevent brute-force / abuse.
# Format: path prefix → (max_requests, window_seconds)
_RATE_LIMIT_RULES: dict[str, tuple[int, int]] = {
    "/api/v1/auth/refresh": (20, 60),  # 20 refreshes per minute per IP
    "/api/v1/auth/logout": (20, 60),
    "/api/v1/auth/google": (10, 60),  # 10 OAuth initiations per minute
    "/api/v1/auth/outlook": (10, 60),
    "/auth/outlook/callback": (10, 60),
    "/api/v1/auth/callback": (10, 60),
}

# In-memory sliding-window counters: {(ip, path_prefix) → [timestamp, ...]}
# A real deployment should use Redis; this covers the portfolio/single-instance case.
_rate_counters: dict[tuple[str, str], list[float]] = defaultdict(list)


def _client_ip(request: Request) -> str:
    forwarded = request.headers.get("X-Forwarded-For")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


def _check_rate_limit(ip: str, path: str) -> bool:
    """Return True if the request is allowed, False if it exceeds the limit."""
    now = time.monotonic()
    for prefix, (max_req, window_s) in _RATE_LIMIT_RULES.items():
        if path.startswith(prefix):
            key = (ip, prefix)
            timestamps = _rate_counters[key]
            cutoff = now - window_s
            # Evict expired entries
            _rate_counters[key] = [t for t in timestamps if t > cutoff]
            if len(_rate_counters[key]) >= max_req:
                return False
            _rate_counters[key].append(now)
            return True
    return True


class RequestIDMiddleware(BaseHTTPMiddleware):
    """
    Injects a UUID request ID into every response header and structlog context.
    All log lines emitted during a request automatically include request_id.
    Also enforces per-IP rate limits on auth endpoints.
    """

    async def dispatch(self, request: Request, call_next) -> Response:  # type: ignore[override]
        # Rate limiting before processing
        if not _check_rate_limit(_client_ip(request), request.url.path):
            logger.warning(
                "rate_limit.exceeded",
                path=request.url.path,
                ip=_client_ip(request),
            )
            return JSONResponse(
                status_code=429,
                content={
                    "error": {
                        "code": "RATE_LIMITED",
                        "message": "Too many requests. Please slow down.",
                    }
                },
            )

        request_id = str(uuid.uuid4())

        structlog.contextvars.clear_contextvars()
        structlog.contextvars.bind_contextvars(request_id=request_id)

        start = time.perf_counter()
        response: Response = await call_next(request)
        duration_ms = round((time.perf_counter() - start) * 1000, 2)

        if request.url.path not in _SILENT_PATHS:
            logger.info(
                "http.request",
                method=request.method,
                path=request.url.path,
                status_code=response.status_code,
                duration_ms=duration_ms,
            )

        response.headers["X-Request-ID"] = request_id
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
        if not get_settings().DEBUG:
            response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
        return response
