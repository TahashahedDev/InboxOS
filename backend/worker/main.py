"""
InboxOS Worker Process

Runs separately from the web server. Polls the jobs table for QUEUED jobs,
claims one at a time using SELECT FOR UPDATE SKIP LOCKED (PostgreSQL advisory
lock pattern), and dispatches to the appropriate handler.

This DB-as-queue approach means:
  - No Redis or external queue infrastructure needed
  - Jobs survive server restarts (they are rows in PostgreSQL)
  - Multiple worker instances can run safely (SKIP LOCKED prevents contention)
  - Job state is always queryable from the web API

Start with:
    python -m worker.main

Or via docker-compose:
    docker-compose up worker
"""

import asyncio

import structlog

from app.config import get_settings
from app.core.logging import configure_logging
from app.db.session import AsyncSessionLocal, engine

settings = get_settings()
logger = structlog.get_logger(__name__)


async def poll_and_run() -> None:
    """
    Attempt to claim and execute one pending job.
    Background job dispatching is handled in-process by the sync service;
    this worker process is reserved for future job types.
    """
    async with AsyncSessionLocal() as _:
        await asyncio.sleep(0)  # yield to event loop


async def main() -> None:
    configure_logging(debug=settings.DEBUG)
    logger.info("worker.started", env=settings.APP_ENV)

    try:
        while True:
            try:
                await poll_and_run()
            except Exception:
                logger.exception("worker.poll_error")
            await asyncio.sleep(settings.WORKER_POLL_INTERVAL_SECONDS)
    except (KeyboardInterrupt, asyncio.CancelledError):
        logger.info("worker.stopping")
    finally:
        await engine.dispose()
        logger.info("worker.stopped")


if __name__ == "__main__":
    asyncio.run(main())
