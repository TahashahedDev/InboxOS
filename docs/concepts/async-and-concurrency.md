# Async and Concurrency

## In simple words

"Async" lets a single process handle many requests at once by switching to
other work while waiting on something slow (a network call, a database
query) instead of sitting idle. "Concurrency" is the general problem of
multiple things happening at overlapping times and possibly interfering with
each other.

## Why InboxOS uses it

Almost everything InboxOS does is I/O-bound, not CPU-bound: waiting on Gmail,
waiting on Microsoft Graph, waiting on PostgreSQL, waiting on Ollama. FastAPI
and `asyncpg` let one process serve many concurrent requests without
spinning up a thread per request, which is why the entire backend is written
against `async def` and `AsyncSession`.

## How it works here

*Verified in code (`backend/app/sync/service.py`, `backend/app/providers/gmail/provider.py`, `backend/app/auth/service.py`).*

- **`google-api-python-client` is synchronous.** Since Gmail's official
  client library blocks, every call to it is wrapped in
  `asyncio.to_thread()` (see `GmailProvider._run`) so it runs on a background
  thread instead of blocking the event loop.
- **Microsoft Graph calls are native async** via `httpx.AsyncClient` — no
  thread pool needed for Outlook.
- **Bulk Outlook operations use `asyncio.gather()`** to fire multiple
  requests concurrently (`batch_modify_labels`, bulk delete), since Graph's
  batch endpoint caps at 20 requests per call.
- **A real concurrency hazard InboxOS actually guards against:** two
  simultaneous requests both finding an expired OAuth access token could
  both try to refresh it. Google may rotate the refresh token on each
  refresh call, which would invalidate the first request's new refresh
  token if both succeeded independently. `AuthService.get_valid_credentials`
  uses `SELECT FOR UPDATE` to lock the token row, so the second concurrent
  caller waits for the first refresh to finish and commit before reading the
  (now-fresh) token — see `backend/app/auth/repository.py` /
  `oauth_token_repo.get_by_account_id_for_update`.

## Example

Ten browser tabs open the same InboxOS account and all fire an API call at
the exact moment the Gmail access token expires. Without the row lock, up to
ten refresh calls could race Google's token endpoint. With `SELECT FOR
UPDATE`, the first caller wins the lock, refreshes, commits; the other nine
block briefly, then read the already-refreshed token instead of also calling
Google's endpoint.

## Interview question

**Why not just use Python threads (or a sync framework like Flask) for
this instead of async?**

## Short answer

Threads work, but each one carries real memory overhead and the GIL still
serializes CPU-bound Python code between them; for a workload that's almost
entirely waiting on network I/O, `asyncio` lets one process hold thousands of
in-flight requests cheaply. The one place InboxOS *does* need threads is
exactly where a dependency forces it — the synchronous Gmail client library —
handled narrowly with `asyncio.to_thread()` rather than making the whole
stack synchronous.

## Further reading

- [Python docs — asyncio](https://docs.python.org/3/library/asyncio.html)
- [PostgreSQL — Explicit Locking](https://www.postgresql.org/docs/current/explicit-locking.html)
