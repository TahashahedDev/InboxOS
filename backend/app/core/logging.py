import logging

import structlog
from structlog.types import EventDict, WrappedLogger

# Values for these keys are always scrubbed from log output.
# Prevents tokens / secrets from leaking into log aggregators.
_SENSITIVE_KEYS = frozenset(
    {
        "access_token",
        "refresh_token",
        "password",
        "secret",
        "authorization",
        "token",
        "key",
        "credential",
        "client_secret",
        "encryption_key",
    }
)


def _scrub_sensitive_fields(
    logger: WrappedLogger, method_name: str, event_dict: EventDict
) -> EventDict:
    for k in list(event_dict.keys()):
        if any(sensitive in k.lower() for sensitive in _SENSITIVE_KEYS):
            event_dict[k] = "[REDACTED]"
    return event_dict


def configure_logging(debug: bool = False) -> None:
    level = logging.DEBUG if debug else logging.INFO
    logging.basicConfig(level=level, format="%(message)s")

    processors: list = [
        structlog.contextvars.merge_contextvars,
        structlog.processors.add_log_level,
        structlog.processors.TimeStamper(fmt="iso"),
        # Note: structlog.stdlib.add_logger_name requires StdlibLoggerFactory.
        # We use PrintLoggerFactory for simplicity; logger name is passed via
        # structlog.get_logger(__name__) and bound as a contextvars key instead.
        _scrub_sensitive_fields,
        structlog.processors.StackInfoRenderer(),
        structlog.processors.ExceptionRenderer(),
    ]

    if debug:
        # Human-readable for local development
        processors.append(structlog.dev.ConsoleRenderer())
    else:
        # JSON for production log aggregators (Datadog, Loki, CloudWatch)
        processors.append(structlog.processors.JSONRenderer())

    structlog.configure(
        processors=processors,
        wrapper_class=structlog.make_filtering_bound_logger(level),
        context_class=dict,
        logger_factory=structlog.PrintLoggerFactory(),
        cache_logger_on_first_use=True,
    )
