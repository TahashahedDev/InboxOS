# The Sync Engine

## In simple words

The sync engine is the code that keeps PostgreSQL's copy of a mailbox
matching the real thing in Gmail or Outlook. It runs in two modes: a slow
"copy everything" mode (full sync) and a fast "copy only what changed" mode
(incremental sync).

## Why InboxOS uses it

Every feature InboxOS offers — search, bulk actions, stats, rules — reads
from PostgreSQL, not live from the provider. That only works if PostgreSQL
stays accurate, which is the sync engine's entire job.

## How it works here

*Verified in code (`backend/app/sync/service.py`, `backend/app/sync/outlook_service.py`).*

**Full sync** (Gmail): enumerate every message ID (paged, 500 at a time) →
skip IDs already in PostgreSQL (so a crashed sync resumes cheaply) → fetch
metadata for the rest in batches of 100 via Gmail's batch API → upsert in
batches of 500 → clean up orphaned rows (messages gone from every Gmail
folder) → refresh stale spam/trash labels → store the current `historyId`.

**Incremental sync** (Gmail): call the History API from the last known
`historyId`, classify each event as added / deleted / label-changed, act on
each, store the new `historyId`. See
[Gmail History API](gmail-history-api.md) for the label re-fetch logic.

**Outlook** mirrors the same two-phase structure using
[Microsoft Graph delta queries](microsoft-delta-sync.md) instead of the
History API.

**Where sync actually runs:** `SyncService.start_sync()` creates a
`SyncJob` row and calls `asyncio.create_task()` — the sync runs as a
background task **inside the same FastAPI process** handling web requests.
`backend/worker/main.py` is a separate scaffolded process intended for this
kind of work, but its `poll_and_run()` is currently `await asyncio.sleep(0)`
— a no-op. **Not currently implemented**: dispatching sync jobs to that
worker process.

**What's handled vs. not, honestly:**

| Failure | Handled? |
|---|---|
| Gmail `historyId` expired (404) | Yes — falls back to full sync automatically |
| Outlook delta token expired (410) | Yes — falls back to full sync automatically |
| Gmail rate limit / quota (429/403) | Yes — exponential backoff, 5 retries, up to 120s delay |
| OAuth token expired mid-sync | Yes — proactive refresh before each provider call |
| Backend process restarts mid-sync | Partially — the stale `SyncJob` is marked `failed` on startup (`_cleanup_stale_jobs` in `main.py`), but there is no resume-from-checkpoint; a fresh sync re-runs from Phase 2's "skip existing" logic, which limits (but doesn't eliminate) wasted work |
| Two syncs started for the same account simultaneously | Handled at the API level — `start_sync()` checks for an existing running job first, but this check is not atomic under true concurrent requests; a race is possible in principle |

## Example

A user connects Gmail with 20,000 messages. Full sync takes a few minutes,
paced at roughly 250 quota units/second. The user closes the laptop. Ten
minutes later they reopen the dashboard — `useSync`'s 10-minute timer fires
an incremental sync, which typically returns in under a second because
almost nothing changed.

## Interview question

**If the full sync crashes at message 15,000 of 20,000, what happens?**

## Short answer

The `SyncJob` row is marked `failed` with an error message (or `failed` on
next backend restart if the process itself died). The 15,000 already-upserted
rows remain in PostgreSQL. On retry, Phase 2's "skip IDs already in DB" check
means those 15,000 aren't re-fetched — only the remaining ~5,000 are. Progress
tracking itself isn't preserved across the crash (the new job starts its own
counter), but the expensive work already done isn't wasted.

## Further reading

- [Gmail API — Synchronizing Clients with the History API](https://developers.google.com/gmail/api/guides/sync)
- [Microsoft Graph — delta query for messages](https://learn.microsoft.com/en-us/graph/delta-query-messages)
