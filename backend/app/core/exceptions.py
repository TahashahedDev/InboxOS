import structlog
from fastapi import Request
from fastapi.responses import JSONResponse

logger = structlog.get_logger(__name__)


# ---------------------------------------------------------------------------
# Exception hierarchy
# ---------------------------------------------------------------------------


class InboxOSError(Exception):
    def __init__(self, error_code: str, message: str, status_code: int = 500) -> None:
        self.error_code = error_code
        self.message = message
        self.status_code = status_code
        super().__init__(message)


class AuthError(InboxOSError):
    def __init__(self, error_code: str, message: str) -> None:
        super().__init__(error_code, message, status_code=401)


class TokenExpiredError(AuthError):
    def __init__(self) -> None:
        super().__init__(
            "TOKEN_EXPIRED",
            "Your session has expired. Please sign in again.",
        )


class TokenRevokedError(AuthError):
    def __init__(self) -> None:
        super().__init__(
            "TOKEN_REVOKED",
            "Email access has been revoked. Please reconnect your account.",
        )


class InvalidScopeError(AuthError):
    def __init__(self) -> None:
        super().__init__(
            "INVALID_SCOPE",
            "Insufficient Gmail permissions. Please reconnect and grant the required scopes.",
        )


class NotFoundError(InboxOSError):
    def __init__(self, resource: str) -> None:
        super().__init__(
            "NOT_FOUND",
            f"{resource} not found.",
            status_code=404,
        )


class GmailAPIError(InboxOSError):
    def __init__(self, error_code: str, message: str, status_code: int = 502) -> None:
        super().__init__(error_code, message, status_code)


class QuotaExceededError(GmailAPIError):
    def __init__(self) -> None:
        super().__init__(
            "QUOTA_EXCEEDED",
            "Gmail API quota exceeded. Please try again later.",
            status_code=429,
        )


class RateLimitError(GmailAPIError):
    def __init__(self) -> None:
        super().__init__(
            "RATE_LIMITED",
            "Gmail API rate limit reached. Backing off.",
            status_code=429,
        )


class MessageNotFoundError(GmailAPIError):
    def __init__(self, message_id: str) -> None:
        super().__init__(
            "MESSAGE_NOT_FOUND",
            f"Gmail message {message_id} not found.",
            status_code=404,
        )


class RuleError(InboxOSError):
    def __init__(self, error_code: str, message: str) -> None:
        super().__init__(error_code, message, status_code=422)


class InvalidConditionError(RuleError):
    def __init__(self, detail: str) -> None:
        super().__init__("INVALID_CONDITION", f"Invalid rule condition: {detail}")


class InvalidActionError(RuleError):
    def __init__(self, detail: str) -> None:
        super().__init__("INVALID_ACTION", f"Invalid rule action: {detail}")


class JobError(InboxOSError):
    def __init__(self, error_code: str, message: str) -> None:
        super().__init__(error_code, message, status_code=409)


class JobAlreadyRunningError(JobError):
    def __init__(self) -> None:
        super().__init__("JOB_ALREADY_RUNNING", "A job is already running for this account.")


class JobNotFoundError(JobError):
    def __init__(self, job_id: str) -> None:
        super().__init__("JOB_NOT_FOUND", f"Job {job_id} not found.")


# ---------------------------------------------------------------------------
# FastAPI exception handlers
# ---------------------------------------------------------------------------


async def inboxos_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, InboxOSError)
    logger.warning(
        "request.error",
        error_code=exc.error_code,
        message=exc.message,
        status_code=exc.status_code,
        path=str(request.url.path),
    )
    return JSONResponse(
        status_code=exc.status_code,
        content={"error": {"code": exc.error_code, "message": exc.message}},
    )


async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    from fastapi import HTTPException

    # Let FastAPI's built-in HTTPException handler deal with 4xx/5xx HTTP errors.
    # This handler is only for genuinely unexpected exceptions.
    if isinstance(exc, HTTPException):
        return JSONResponse(
            status_code=exc.status_code,
            content={"error": {"code": "HTTP_ERROR", "message": exc.detail}},
        )

    logger.exception("request.unhandled_error", path=str(request.url.path))
    return JSONResponse(
        status_code=500,
        content={
            "error": {
                "code": "INTERNAL_ERROR",
                "message": "An unexpected error occurred.",
            }
        },
    )
