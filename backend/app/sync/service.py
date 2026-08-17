"""
SyncService — orchestrates Gmail sync in background asyncio tasks.

Full sync flow:
  1. Enumerate all message IDs (pages of 500) for accurate total count.
  2. Skip IDs already in DB (resumable — safe to re-run after quota failure).
  3. Fetch metadata in batches of 100 with timing-based rate control.
  4. Accumulate rows and upsert in batches of 500 for fewer DB round-trips.
  5. Store historyId on GmailAccount for future incremental syncs.

Incremental sync flow (History API):
  1. Fetch all history pages since last known historyId.
  2. Collect added/deleted message IDs and label changes.
  3. Fetch metadata for new messages; delete removed; update labels.
  4. Falls back to full sync if history has expired (>30 days).

Quota math:
  100 messages × 5 units = 500 units per batch.
  Gmail limit: 250 units/second per user.
  Timing-based sleep: each batch window is 2 seconds minimum.
  → 500 units / 2s = 250 units/second average — exactly at limit.
  Actual processing time per batch reduces effective wait time, keeping
  throughput as high as possible without exceeding quota.
"""

from __future__ import annotations

import asyncio
import time
import uuid
from email.utils import parseaddr

import structlog
from sqlalchemy import update

from app.auth.models import GmailAccount
from app.auth.repository import gmail_account_repo
from app.auth.service import AuthService
from app.core.exceptions import QuotaExceededError, RateLimitError
from app.db.session import AsyncSessionLocal
from app.emails.labels import compute_label_flags
from app.emails.repository import email_repo, sync_job_repo
from app.providers.gmail.provider import GmailProvider
from app.sync.schemas import StartSyncResponse, SyncJobOut, SyncStatusResponse
from app.sync.utils import (
    now_ms as _shared_now_ms,
)
from app.sync.utils import (
    utcnow as _shared_utcnow,
)

logger = structlog.get_logger(__name__)

_auth_service = AuthService()

BATCH_SIZE = 100  # Gmail batch HTTP API max; 100 × 5 units = 500 units/batch
RATE_WINDOW_S = 2.0  # 500 units / 250 limit = 2s minimum window per batch
DB_WRITE_BATCH = 500  # accumulate rows before DB write to reduce round-trips
PROGRESS_UPDATE_EVERY = 500  # update SyncJob every N messages processed
MAX_QUOTA_RETRIES = 5  # exponential backoff attempts before giving up


def _job_to_out(job) -> SyncJobOut:
    total = job.total_messages or 0
    pct = round((job.processed_messages / total) * 100, 1) if total > 0 else 0.0
    return SyncJobOut(
        id=str(job.id),
        sync_type=job.sync_type,
        status=job.status,
        total_messages=job.total_messages,
        processed_messages=job.processed_messages,
        progress_pct=pct,
        started_at=job.started_at,
        completed_at=job.completed_at,
        error_message=job.error_message,
    )


def _parse_sender(from_header: str | None) -> tuple[str | None, str | None]:
    if not from_header:
        return None, None
    name, addr = parseaddr(from_header)
    return name or None, addr.lower() or None


def _label_flags(label_ids: list[str]) -> dict:
    return compute_label_flags(label_ids)


def _build_email_row(h, gmail_account_id) -> dict:
    sender_name, sender_email = _parse_sender(h.sender)
    label_flags = _label_flags(h.label_ids)
    date_ms: int | None = None
    if h.date is not None:
        date_ms = int(h.date.timestamp() * 1000)
    return {
        "gmail_account_id": gmail_account_id,
        "gmail_message_id": h.id,
        "thread_id": h.thread_id,
        "subject": h.subject,
        "sender_name": sender_name,
        "sender_email": sender_email,
        "recipients": h.recipients,
        "snippet": h.snippet or "",
        "label_ids": h.label_ids,
        "date": date_ms,
        "history_id": h.history_id,
        "created_at": _utcnow(),
        "updated_at": _utcnow(),
        **label_flags,
    }


async def _fetch_with_backoff(provider: GmailProvider, chunk_ids: list[str]) -> list:
    """Fetch a batch with exponential backoff on quota/rate errors."""
    delay = 10.0
    for attempt in range(MAX_QUOTA_RETRIES):
        try:
            return await provider.get_messages_batch(chunk_ids)
        except (QuotaExceededError, RateLimitError) as exc:
            if attempt == MAX_QUOTA_RETRIES - 1:
                raise
            logger.warning(
                "sync.quota_backoff",
                attempt=attempt + 1,
                delay=delay,
                error=str(exc),
            )
            await asyncio.sleep(delay)
            delay = min(delay * 2, 120.0)
    return []


class SyncService:
    async def start_sync(
        self,
        db,
        gmail_account_id: uuid.UUID,
        sync_type: str = "auto",
        force_full: bool = False,
    ) -> StartSyncResponse:
        existing = await sync_job_repo.get_running_for_account(db, gmail_account_id)
        if existing:
            return StartSyncResponse(
                job_id=str(existing.id),
                status=existing.status,
                message="A sync is already in progress.",
            )

        account = await gmail_account_repo.get_by_id(db, gmail_account_id)
        has_history = bool(account and account.gmail_history_id and account.last_full_sync_at)

        # Use incremental when: not forced full + account has history + caller wants
        # auto or explicit incremental.
        use_incremental = not force_full and has_history and sync_type in ("auto", "incremental")

        if use_incremental:
            job = await sync_job_repo.create(db, gmail_account_id, "incremental")
            asyncio.create_task(
                self._run_incremental_sync(
                    job.id,
                    gmail_account_id,
                    account.gmail_history_id,  # type: ignore[union-attr]
                )
            )
            return StartSyncResponse(
                job_id=str(job.id),
                status="pending",
                message="Incremental sync started.",
            )

        job = await sync_job_repo.create(db, gmail_account_id, "full")
        asyncio.create_task(self._run_full_sync(job.id, gmail_account_id))

        return StartSyncResponse(
            job_id=str(job.id),
            status="pending",
            message="Full sync started.",
        )

    async def get_status(self, db, gmail_account_id: uuid.UUID) -> SyncStatusResponse:
        job = await sync_job_repo.get_latest_for_account(db, gmail_account_id)
        if job is None:
            return SyncStatusResponse(job=None)
        return SyncStatusResponse(job=_job_to_out(job))

    async def _run_full_sync(self, job_id: uuid.UUID, gmail_account_id: uuid.UUID) -> None:
        log = logger.bind(job_id=str(job_id), account_id=str(gmail_account_id))

        async with AsyncSessionLocal() as db:
            try:
                await sync_job_repo.update_status(
                    db, job_id, status="running", started_at=_now_ms()
                )

                account = await gmail_account_repo.get_by_id(db, gmail_account_id)
                if account is None:
                    raise ValueError("GmailAccount not found")

                credentials = await _auth_service.get_valid_credentials(db, account)
                provider = GmailProvider(credentials)

                # Phase 1: collect all message IDs from Gmail
                log.info("sync.collect_ids.start")
                all_ids: list[str] = []
                page_token: str | None = None
                while True:
                    ids, page_token, _ = await provider.list_message_ids(
                        page_token=page_token, max_results=500
                    )
                    all_ids.extend(ids)
                    if not page_token:
                        break

                total_in_gmail = len(all_ids)
                log.info("sync.collect_ids.done", total=total_in_gmail)

                # Phase 2: skip IDs already in DB (resumable sync)
                existing_ids = await email_repo.get_existing_gmail_message_ids(db, gmail_account_id)
                pending_ids = [mid for mid in all_ids if mid not in existing_ids]
                skipped = len(existing_ids)
                log.info(
                    "sync.resume_check",
                    total=total_in_gmail,
                    already_synced=skipped,
                    to_fetch=len(pending_ids),
                )

                await sync_job_repo.update_status(
                    db,
                    job_id,
                    status="running",
                    total_messages=total_in_gmail,
                    processed_messages=skipped,
                )

                # Phase 3: fetch metadata + upsert for pending IDs
                processed = skipped
                pending_rows: list[dict] = []

                for i in range(0, len(pending_ids), BATCH_SIZE):
                    t_start = time.time()

                    chunk_ids = pending_ids[i : i + BATCH_SIZE]
                    headers = await _fetch_with_backoff(provider, chunk_ids)
                    pending_rows.extend([_build_email_row(h, gmail_account_id) for h in headers])
                    processed += len(headers)

                    # Write to DB when buffer is full or we've finished
                    is_last_batch = i + BATCH_SIZE >= len(pending_ids)
                    if pending_rows and (len(pending_rows) >= DB_WRITE_BATCH or is_last_batch):
                        await email_repo.upsert_batch(db, pending_rows)
                        pending_rows = []

                    # Throttle progress updates to avoid hammering the DB
                    prev_bucket = (processed - len(headers)) // PROGRESS_UPDATE_EVERY
                    curr_bucket = processed // PROGRESS_UPDATE_EVERY
                    if curr_bucket > prev_bucket or i + BATCH_SIZE >= len(pending_ids):
                        await sync_job_repo.update_status(
                            db, job_id, status="running", processed_messages=processed
                        )
                        log.debug(
                            "sync.progress",
                            processed=processed,
                            total=total_in_gmail,
                            pct=round(processed / total_in_gmail * 100, 1) if total_in_gmail else 0,
                        )

                    # Timing-based rate control: sleep only the remaining time in the window
                    if i + BATCH_SIZE < len(pending_ids):
                        elapsed = time.time() - t_start
                        await asyncio.sleep(max(0.0, RATE_WINDOW_S - elapsed))

                # Phase 4: delete DB rows for messages that no longer exist in Gmail.
                # list_message_ids() above excludes SPAM and TRASH by default, so we
                # also enumerate those folders to avoid deleting legitimately-trashed
                # messages. Only rows absent from ALL Gmail folders are orphans.
                spam_trash_ids: set[str] = set()
                for label_query in ("in:spam", "in:trash"):
                    st_page: str | None = None
                    while True:
                        st_ids, st_page, _ = await provider.list_message_ids(
                            query=label_query, page_token=st_page, max_results=500
                        )
                        spam_trash_ids.update(st_ids)
                        if not st_page:
                            break

                all_known_ids = set(all_ids) | spam_trash_ids
                orphan_ids = existing_ids - all_known_ids
                if orphan_ids:
                    deleted_orphans = await email_repo.delete_by_gmail_ids(
                        db, list(orphan_ids), gmail_account_id
                    )
                    log.info(
                        "sync.full.orphan_cleanup",
                        orphans_found=len(orphan_ids),
                        deleted=deleted_orphans,
                    )

                # Phase 4b: re-fetch emails whose DB labels are stale.
                # list_message_ids() returns only inbox messages (no spam/trash).
                # If an email now appears in all_ids (inbox) but DB says SPAM/TRASH,
                # its labels are stale — full sync skipped it because it already
                # existed. Re-fetch from Gmail to get current label state.
                stale_in_db = await email_repo.get_gmail_ids_with_spam_or_trash(
                    db, gmail_account_id
                )
                stale_now_inbox = [mid for mid in all_ids if mid in stale_in_db]
                if stale_now_inbox:
                    log.info("sync.full.stale_label_refresh", count=len(stale_now_inbox))
                    stale_rows: list[dict] = []
                    for i in range(0, len(stale_now_inbox), BATCH_SIZE):
                        chunk = stale_now_inbox[i : i + BATCH_SIZE]
                        headers = await _fetch_with_backoff(provider, chunk)
                        stale_rows.extend([_build_email_row(h, gmail_account_id) for h in headers])
                    if stale_rows:
                        await email_repo.upsert_batch(db, stale_rows)
                    log.info("sync.full.stale_label_refresh.done", refreshed=len(stale_rows))

                # Phase 5: store historyId + last_full_sync_at on GmailAccount
                profile = await provider.get_profile()
                history_id = profile.get("historyId")
                if history_id:
                    await db.execute(
                        update(GmailAccount)
                        .where(GmailAccount.id == gmail_account_id)
                        .values(
                            gmail_history_id=history_id,
                            last_full_sync_at=_utcnow(),
                        )
                    )
                    await db.commit()

                await sync_job_repo.update_status(
                    db,
                    job_id,
                    status="completed",
                    processed_messages=processed,
                    completed_at=_now_ms(),
                )
                log.info("sync.completed", total=total_in_gmail, processed=processed)

            except Exception as exc:
                log.error("sync.failed", error=str(exc))
                try:
                    async with AsyncSessionLocal() as err_db:
                        await sync_job_repo.update_status(
                            err_db,
                            job_id,
                            status="failed",
                            error_message=str(exc),
                            completed_at=_now_ms(),
                        )
                except Exception:
                    log.exception("sync.failed.status_update_error")

    async def _run_incremental_sync(
        self,
        job_id: uuid.UUID,
        gmail_account_id: uuid.UUID,
        start_history_id: str,
    ) -> None:
        log = logger.bind(
            job_id=str(job_id),
            account_id=str(gmail_account_id),
            start_history_id=start_history_id,
        )

        async with AsyncSessionLocal() as db:
            try:
                await sync_job_repo.update_status(
                    db, job_id, status="running", started_at=_now_ms()
                )

                account = await gmail_account_repo.get_by_id(db, gmail_account_id)
                if account is None:
                    raise ValueError("GmailAccount not found")

                credentials = await _auth_service.get_valid_credentials(db, account)
                provider = GmailProvider(credentials)

                # Collect all history pages
                t_incremental_start = time.time()
                log.info("sync.incremental.start", history_id=start_history_id)
                added_ids: set[str] = set()
                deleted_ids: set[str] = set()
                label_changes: dict[str, list[str]] = {}  # gmail_id → new label_ids snapshot
                latest_history_id = start_history_id

                page_token: str | None = None
                while True:
                    page = await provider.get_history(start_history_id, page_token=page_token)
                    latest_history_id = page.history_id

                    if (
                        not page.records
                        and not page.next_page_token
                        and page.history_id == start_history_id
                    ):
                        log.info("sync.incremental.no_changes")
                        break

                    for record in page.records:
                        for ref in record.messages_added:
                            added_ids.add(ref.id)
                        for ref in record.messages_deleted:
                            deleted_ids.add(ref.id)
                        for gmail_id, label_ids in record.labels_added:
                            current = label_changes.get(gmail_id, [])
                            label_changes[gmail_id] = list(set(current) | set(label_ids))
                        for gmail_id, label_ids in record.labels_removed:
                            current = label_changes.get(gmail_id, [])
                            label_changes[gmail_id] = [
                                lbl for lbl in current if lbl not in label_ids
                            ]

                    if not page.next_page_token:
                        break
                    page_token = page.next_page_token

                # Messages added then deleted in the same history window: skip
                added_ids -= deleted_ids

                total = len(added_ids) + len(deleted_ids) + len(label_changes)
                log.info(
                    "sync.incremental.collected",
                    added=len(added_ids),
                    deleted=len(deleted_ids),
                    label_changes=len(label_changes),
                )

                await sync_job_repo.update_status(
                    db, job_id, status="running", total_messages=total, processed_messages=0
                )

                processed = 0

                # Fetch metadata for new messages
                added_list = list(added_ids)
                for i in range(0, len(added_list), BATCH_SIZE):
                    t_start = time.time()
                    chunk = added_list[i : i + BATCH_SIZE]
                    headers = await _fetch_with_backoff(provider, chunk)
                    rows = [_build_email_row(h, gmail_account_id) for h in headers]
                    if rows:
                        await email_repo.upsert_batch(db, rows)
                    processed += len(headers)
                    # Throttle progress updates to avoid hammering the DB
                    prev_bucket = (processed - len(headers)) // PROGRESS_UPDATE_EVERY
                    curr_bucket = processed // PROGRESS_UPDATE_EVERY
                    if curr_bucket > prev_bucket or i + BATCH_SIZE >= len(added_list):
                        await sync_job_repo.update_status(
                            db, job_id, status="running", processed_messages=processed
                        )
                    if i + BATCH_SIZE < len(added_list):
                        elapsed = time.time() - t_start
                        await asyncio.sleep(max(0.0, RATE_WINDOW_S - elapsed))

                # Delete removed messages
                if deleted_ids:
                    deleted_count = await email_repo.delete_by_gmail_ids(
                        db, list(deleted_ids), gmail_account_id
                    )
                    processed += deleted_count
                    log.info("sync.incremental.deleted", count=deleted_count)

                # Re-fetch messages with label changes for accurate current state.
                # We cannot reconstruct label state from history deltas alone: the
                # history events are relative changes with no baseline, so starting
                # from an empty dict loses all existing labels. Re-fetching gives us
                # the authoritative current label snapshot directly from Gmail.
                #
                # IMPORTANT: we use update_existing_batch (UPDATE, not upsert) so that
                # emails the user permanently deleted from InboxOS (DB row gone) are
                # never re-inserted by a stale label-change event in Gmail history.
                candidate_ids = [
                    mid
                    for mid in label_changes
                    if mid not in added_ids  # already fetched and upserted above
                ]
                # Narrow to IDs that still exist in InboxOS — skip permanently deleted ones.
                existing_set = await email_repo.get_existing_in_set(
                    db, gmail_account_id, set(candidate_ids)
                )
                changed_ids_to_refetch = [mid for mid in candidate_ids if mid in existing_set]
                if changed_ids_to_refetch:
                    for i in range(0, len(changed_ids_to_refetch), BATCH_SIZE):
                        t_start = time.time()
                        chunk = changed_ids_to_refetch[i : i + BATCH_SIZE]
                        headers = await _fetch_with_backoff(provider, chunk)
                        rows = [_build_email_row(h, gmail_account_id) for h in headers]
                        if rows:
                            await email_repo.upsert_batch(db, rows)
                        processed += len(headers)
                        await sync_job_repo.update_status(
                            db, job_id, status="running", processed_messages=processed
                        )
                        if i + BATCH_SIZE < len(changed_ids_to_refetch):
                            elapsed = time.time() - t_start
                            await asyncio.sleep(max(0.0, RATE_WINDOW_S - elapsed))
                else:
                    processed += len(label_changes)

                # Update history ID on GmailAccount
                await db.execute(
                    update(GmailAccount)
                    .where(GmailAccount.id == gmail_account_id)
                    .values(gmail_history_id=latest_history_id)
                )
                await db.commit()

                await sync_job_repo.update_status(
                    db,
                    job_id,
                    status="completed",
                    processed_messages=processed,
                    completed_at=_now_ms(),
                )
                elapsed = round(time.time() - t_incremental_start, 2)
                log.info(
                    "sync.incremental.completed",
                    processed=processed,
                    latest_history_id=latest_history_id,
                    elapsed_s=elapsed,
                )

            except Exception as exc:
                log.error("sync.incremental.failed", error=str(exc))
                # Check if this is a history-expired error and fall back to full sync
                if "history" in str(exc).lower() or "404" in str(exc):
                    log.warning("sync.incremental.fallback_to_full")
                    await self._run_full_sync(job_id, gmail_account_id)
                    return
                try:
                    async with AsyncSessionLocal() as err_db:
                        await sync_job_repo.update_status(
                            err_db,
                            job_id,
                            status="failed",
                            error_message=str(exc),
                            completed_at=_now_ms(),
                        )
                except Exception:
                    log.exception("sync.incremental.status_update_error")


def _now_ms() -> int:
    return _shared_now_ms()


def _utcnow():
    return _shared_utcnow()


sync_service = SyncService()
