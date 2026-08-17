"""
OutlookSyncService — orchestrates Microsoft Graph incremental and full syncs.

Full sync flow:
  1. Fetch inbox folder ID (cache on account if not present).
  2. Enumerate all message IDs via /me/messages (paged).
  3. Skip IDs already in DB (resumable).
  4. Fetch metadata in parallel batches of 10.
  5. Upsert in batches of 500.
  6. Fetch initial delta token — stored on OutlookAccount.delta_token.

Incremental sync flow (delta queries):
  1. GET /me/messages/delta?$deltatoken=<token>
  2. Parse added/deleted messages from delta response.
  3. Upsert added/changed, delete removed.
  4. Store new delta token on OutlookAccount.
  Falls back to full sync if delta token has expired (Graph returns 410).
"""

from __future__ import annotations

import asyncio
import time
import uuid

import structlog
from sqlalchemy import update

from app.auth.models import OutlookAccount
from app.auth.outlook_service import outlook_auth_service
from app.auth.repository import outlook_account_repo
from app.core.exceptions import QuotaExceededError, RateLimitError
from app.db.session import AsyncSessionLocal
from app.emails.labels import compute_label_flags
from app.emails.repository import email_repo, sync_job_repo
from app.providers.outlook.provider import OutlookProvider
from app.sync.schemas import StartSyncResponse, SyncJobOut, SyncStatusResponse
from app.sync.utils import (
    now_ms as _shared_now_ms,
)
from app.sync.utils import (
    utcnow as _shared_utcnow,
)

logger = structlog.get_logger(__name__)

BATCH_SIZE = 20  # IDs per wave (fetched serially inside get_messages_batch)
RATE_WINDOW_S = 2.0  # spacing between waves
DB_WRITE_BATCH = 500
PROGRESS_UPDATE_EVERY = 200
MAX_RETRIES = 5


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


def _parse_sender(sender_raw: dict) -> tuple[str | None, str | None]:
    email_obj = sender_raw.get("emailAddress", {})
    name = email_obj.get("name") or None
    addr = (email_obj.get("address") or "").lower() or None
    return name, addr


def _split_sender(sender: str | None) -> tuple[str | None, str | None]:
    """Parse 'Name <email>' or bare 'email' string into (name, email)."""
    if not sender:
        return None, None
    if "<" in sender and sender.endswith(">"):
        name, _, addr = sender.rpartition("<")
        return name.strip() or None, addr.rstrip(">").strip().lower() or None
    return None, sender.strip().lower() or None


def _label_flags(label_ids: list[str]) -> dict:
    return compute_label_flags(label_ids)


def _parse_date_ms(date_str: str | None) -> int | None:
    if not date_str:
        return None
    try:
        from datetime import datetime

        dt = datetime.fromisoformat(date_str.replace("Z", "+00:00"))
        return int(dt.timestamp() * 1000)
    except Exception:
        return None


def _build_email_row(
    msg: dict,
    outlook_account_id: uuid.UUID,
    inbox_folder_id: str | None,
) -> dict:
    from app.providers.outlook.provider import _build_label_ids

    sender_raw = msg.get("sender", {})
    sender_name, sender_email = _parse_sender(sender_raw)
    recipients = [r.get("emailAddress", {}).get("address", "") for r in msg.get("toRecipients", [])]
    label_ids = _build_label_ids(msg, inbox_folder_id)
    label_flags = _label_flags(label_ids)

    return {
        "outlook_account_id": outlook_account_id,
        "gmail_account_id": None,
        "gmail_message_id": msg["id"],
        "thread_id": msg.get("conversationId", ""),
        "subject": msg.get("subject"),
        "sender_name": sender_name,
        "sender_email": sender_email,
        "recipients": recipients,
        "snippet": msg.get("bodyPreview", ""),
        "label_ids": label_ids,
        "date": _parse_date_ms(msg.get("receivedDateTime")),
        "history_id": "",
        "created_at": _utcnow(),
        "updated_at": _utcnow(),
        **label_flags,
    }


async def _fetch_with_backoff(provider: OutlookProvider, chunk_ids: list[str]) -> list:
    # Start at 15s — above Graph's typical Retry-After of 8-10s for personal accounts
    delay = 15.0
    for attempt in range(MAX_RETRIES):
        try:
            return await provider.get_messages_batch(chunk_ids)
        except (QuotaExceededError, RateLimitError) as exc:
            if attempt == MAX_RETRIES - 1:
                raise
            logger.warning("outlook.sync.backoff", attempt=attempt + 1, delay=delay, error=str(exc))
            await asyncio.sleep(delay)
            delay = min(delay * 2, 60.0)
    return []


class OutlookSyncService:
    async def start_sync(
        self,
        db,
        outlook_account_id: uuid.UUID,
        sync_type: str = "auto",
        force_full: bool = False,
    ) -> StartSyncResponse:
        existing = await sync_job_repo.get_running_for_outlook_account(db, outlook_account_id)
        if existing:
            return StartSyncResponse(
                job_id=str(existing.id),
                status=existing.status,
                message="A sync is already in progress.",
            )

        account = await outlook_account_repo.get_by_id(db, outlook_account_id)
        has_delta = bool(account and account.delta_token)

        use_incremental = not force_full and has_delta and sync_type in ("auto", "incremental")

        if use_incremental:
            job = await sync_job_repo.create_outlook(db, outlook_account_id, "incremental")
            asyncio.create_task(
                self._run_incremental_sync(
                    job.id,
                    outlook_account_id,
                    account.delta_token,  # type: ignore[union-attr]
                )
            )
            return StartSyncResponse(
                job_id=str(job.id),
                status="pending",
                message="Incremental sync started.",
            )

        job = await sync_job_repo.create_outlook(db, outlook_account_id, "full")
        asyncio.create_task(self._run_full_sync(job.id, outlook_account_id))
        return StartSyncResponse(
            job_id=str(job.id),
            status="pending",
            message="Full sync started.",
        )

    async def get_status(self, db, outlook_account_id: uuid.UUID) -> SyncStatusResponse:
        job = await sync_job_repo.get_latest_for_outlook_account(db, outlook_account_id)
        if job is None:
            return SyncStatusResponse(job=None)
        return SyncStatusResponse(job=_job_to_out(job))

    async def _run_full_sync(self, job_id: uuid.UUID, outlook_account_id: uuid.UUID) -> None:
        log = logger.bind(job_id=str(job_id), account_id=str(outlook_account_id))

        async with AsyncSessionLocal() as db:
            try:
                await sync_job_repo.update_status(
                    db, job_id, status="running", started_at=_now_ms()
                )

                account = await outlook_account_repo.get_by_id(db, outlook_account_id)
                if account is None:
                    raise ValueError("OutlookAccount not found")

                access_token = await outlook_auth_service.get_valid_access_token(db, account)
                provider = OutlookProvider(access_token, inbox_folder_id=account.inbox_folder_id)

                # Cache inbox folder ID if not already stored
                if not account.inbox_folder_id:
                    inbox_id = await provider.get_inbox_folder_id()
                    await db.execute(
                        update(OutlookAccount)
                        .where(OutlookAccount.id == outlook_account_id)
                        .values(inbox_folder_id=inbox_id)
                    )
                    await db.commit()
                    account.inbox_folder_id = inbox_id
                    provider = OutlookProvider(access_token, inbox_folder_id=inbox_id)
                    log.info("outlook.sync.inbox_folder_cached", folder_id=inbox_id)

                # Phase 1: collect all message IDs
                log.info("outlook.sync.collect_ids.start")
                all_ids: list[str] = []
                page_token: str | None = None
                while True:
                    ids, page_token, _ = await provider.list_message_ids(
                        page_token=page_token, max_results=100
                    )
                    all_ids.extend(ids)
                    if not page_token:
                        break

                total_in_provider = len(all_ids)
                log.info("outlook.sync.collect_ids.done", total=total_in_provider)

                # Phase 2: skip already-synced IDs
                existing_ids = await email_repo.get_existing_provider_message_ids(
                    db, outlook_account_id, provider="outlook"
                )
                pending_ids = [mid for mid in all_ids if mid not in existing_ids]
                skipped = len(existing_ids)
                log.info(
                    "outlook.sync.resume_check",
                    total=total_in_provider,
                    already_synced=skipped,
                    to_fetch=len(pending_ids),
                )

                await sync_job_repo.update_status(
                    db,
                    job_id,
                    status="running",
                    total_messages=total_in_provider,
                    processed_messages=skipped,
                )

                # Phase 3: fetch metadata and upsert
                processed = skipped
                pending_rows: list[dict] = []

                for i in range(0, len(pending_ids), BATCH_SIZE):
                    t_start = time.time()
                    chunk = pending_ids[i : i + BATCH_SIZE]
                    headers = await _fetch_with_backoff(provider, chunk)
                    _system_labels = {"UNREAD", "STARRED", "INBOX", "IMPORTANT"}
                    for h in headers:
                        sender_name, sender_email = _split_sender(h.sender)
                        date_ms = int(h.date.timestamp() * 1000) if h.date else None
                        label_flags = _label_flags(h.label_ids)
                        pending_rows.append(
                            {
                                "outlook_account_id": outlook_account_id,
                                "gmail_account_id": None,
                                "gmail_message_id": h.id,
                                "thread_id": h.thread_id,
                                "subject": h.subject,
                                "sender_name": sender_name,
                                "sender_email": sender_email,
                                "recipients": h.recipients,
                                "snippet": h.snippet,
                                "label_ids": h.label_ids,
                                "date": date_ms,
                                "history_id": "",
                                "created_at": _utcnow(),
                                "updated_at": _utcnow(),
                                **label_flags,
                            }
                        )
                    processed += len(headers)

                    is_last = i + BATCH_SIZE >= len(pending_ids)
                    if pending_rows and (len(pending_rows) >= DB_WRITE_BATCH or is_last):
                        await email_repo.upsert_batch_outlook(db, pending_rows)
                        pending_rows = []

                    prev_bucket = (processed - len(headers)) // PROGRESS_UPDATE_EVERY
                    curr_bucket = processed // PROGRESS_UPDATE_EVERY
                    if curr_bucket > prev_bucket or is_last:
                        await sync_job_repo.update_status(
                            db, job_id, status="running", processed_messages=processed
                        )

                    if not is_last:
                        elapsed = time.time() - t_start
                        await asyncio.sleep(max(0.0, RATE_WINDOW_S - elapsed))

                # Phase 4: get initial delta token for future incremental syncs
                # Delta queries are not supported for personal Microsoft accounts (returns 400);
                # treat failure here as a warning and complete the sync successfully.
                try:
                    delta_token = await provider.get_initial_delta_token()
                except Exception as dt_exc:
                    delta_token = ""
                    log.warning("outlook.sync.delta_token_unavailable", error=str(dt_exc))
                if delta_token:
                    await db.execute(
                        update(OutlookAccount)
                        .where(OutlookAccount.id == outlook_account_id)
                        .values(delta_token=delta_token, last_full_sync_at=_utcnow())
                    )
                else:
                    # Mark full sync complete even without a delta token
                    await db.execute(
                        update(OutlookAccount)
                        .where(OutlookAccount.id == outlook_account_id)
                        .values(last_full_sync_at=_utcnow())
                    )
                await db.commit()

                await sync_job_repo.update_status(
                    db,
                    job_id,
                    status="completed",
                    processed_messages=processed,
                    completed_at=_now_ms(),
                )
                log.info("outlook.sync.completed", total=total_in_provider, processed=processed)

            except Exception as exc:
                log.error("outlook.sync.failed", error=str(exc))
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
                    log.exception("outlook.sync.status_update_error")

    async def _run_incremental_sync(
        self,
        job_id: uuid.UUID,
        outlook_account_id: uuid.UUID,
        delta_token: str,
    ) -> None:
        log = logger.bind(job_id=str(job_id), account_id=str(outlook_account_id))

        async with AsyncSessionLocal() as db:
            try:
                await sync_job_repo.update_status(
                    db, job_id, status="running", started_at=_now_ms()
                )

                account = await outlook_account_repo.get_by_id(db, outlook_account_id)
                if account is None:
                    raise ValueError("OutlookAccount not found")

                access_token = await outlook_auth_service.get_valid_access_token(db, account)
                provider = OutlookProvider(access_token, inbox_folder_id=account.inbox_folder_id)

                t_start = time.time()
                short_token = delta_token[:20] + "..." if len(delta_token) > 20 else delta_token
                log.info("outlook.sync.incremental.start", delta_token=short_token)

                added_ids: set[str] = set()
                deleted_ids: set[str] = set()
                latest_delta_token = delta_token

                page_token: str | None = None
                while True:
                    page = await provider.get_history(delta_token, page_token=page_token)
                    latest_delta_token = page.history_id

                    if not page.records and not page.next_page_token:
                        log.info("outlook.sync.incremental.no_changes")
                        break

                    for record in page.records:
                        for ref in record.messages_added:
                            added_ids.add(ref.id)
                        for ref in record.messages_deleted:
                            deleted_ids.add(ref.id)

                    if not page.next_page_token:
                        break
                    page_token = page.next_page_token

                added_ids -= deleted_ids
                total = len(added_ids) + len(deleted_ids)
                log.info(
                    "outlook.sync.incremental.collected",
                    added=len(added_ids),
                    deleted=len(deleted_ids),
                )

                await sync_job_repo.update_status(
                    db, job_id, status="running", total_messages=total, processed_messages=0
                )

                processed = 0

                # Fetch and upsert new/changed messages
                added_list = list(added_ids)
                for i in range(0, len(added_list), BATCH_SIZE):
                    t_batch = time.time()
                    chunk = added_list[i : i + BATCH_SIZE]
                    headers = await _fetch_with_backoff(provider, chunk)
                    rows = []
                    for h in headers:
                        sender_name, sender_email = _split_sender(h.sender)
                        date_ms = int(h.date.timestamp() * 1000) if h.date else None
                        label_flags = _label_flags(h.label_ids)
                        rows.append(
                            {
                                "outlook_account_id": outlook_account_id,
                                "gmail_account_id": None,
                                "gmail_message_id": h.id,
                                "thread_id": h.thread_id,
                                "subject": h.subject,
                                "sender_name": sender_name,
                                "sender_email": sender_email,
                                "recipients": h.recipients,
                                "snippet": h.snippet,
                                "label_ids": h.label_ids,
                                "date": date_ms,
                                "history_id": "",
                                "created_at": _utcnow(),
                                "updated_at": _utcnow(),
                                **label_flags,
                            }
                        )
                    if rows:
                        await email_repo.upsert_batch_outlook(db, rows)
                    processed += len(headers)
                    await sync_job_repo.update_status(
                        db, job_id, status="running", processed_messages=processed
                    )
                    elapsed = time.time() - t_batch
                    if i + BATCH_SIZE < len(added_list):
                        await asyncio.sleep(max(0.0, RATE_WINDOW_S - elapsed))

                # Delete removed messages
                if deleted_ids:
                    deleted_count = await email_repo.delete_by_provider_ids(
                        db, list(deleted_ids), outlook_account_id, provider="outlook"
                    )
                    processed += deleted_count
                    log.info("outlook.sync.incremental.deleted", count=deleted_count)

                # Update delta token
                await db.execute(
                    update(OutlookAccount)
                    .where(OutlookAccount.id == outlook_account_id)
                    .values(delta_token=latest_delta_token)
                )
                await db.commit()

                await sync_job_repo.update_status(
                    db,
                    job_id,
                    status="completed",
                    processed_messages=processed,
                    completed_at=_now_ms(),
                )
                elapsed = round(time.time() - t_start, 2)
                log.info(
                    "outlook.sync.incremental.completed",
                    processed=processed,
                    elapsed_s=elapsed,
                )

            except Exception as exc:
                log.error("outlook.sync.incremental.failed", error=str(exc))
                if "delta token" in str(exc).lower() or "410" in str(exc):
                    log.warning("outlook.sync.incremental.fallback_to_full")
                    await self._run_full_sync(job_id, outlook_account_id)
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
                    log.exception("outlook.sync.incremental.status_update_error")


def _now_ms() -> int:
    return _shared_now_ms()


def _utcnow():
    return _shared_utcnow()


outlook_sync_service = OutlookSyncService()
