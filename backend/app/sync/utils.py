"""Shared utilities for sync services."""

from __future__ import annotations

import time
from datetime import UTC, datetime
from typing import Any

from app.sync.schemas import SyncJobOut


def job_to_out(job: Any) -> SyncJobOut:
    total: int = job.total_messages or 0
    processed: int = job.processed_messages or 0
    pct = round((processed / total) * 100, 1) if total > 0 else 0.0
    return SyncJobOut(
        id=str(job.id),
        sync_type=job.sync_type,
        status=job.status,
        total_messages=job.total_messages,
        processed_messages=processed,
        progress_pct=pct,
        started_at=job.started_at,
        completed_at=job.completed_at,
        error_message=job.error_message,
    )


def now_ms() -> int:
    return int(time.time() * 1000)


def utcnow() -> datetime:
    return datetime.now(UTC)
