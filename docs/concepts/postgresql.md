# PostgreSQL in InboxOS

## In simple words

Gmail and Outlook already store the "real" copies of every email. PostgreSQL
is InboxOS's own local working copy — metadata only, not a replacement for
the providers — kept in sync so InboxOS can answer questions instantly
instead of calling an external API every time.

## Why InboxOS uses it

Three concrete reasons show up directly in the schema and code:

1. **JSONB containment queries.** `label_ids` is a JSONB column, letting
   `label:PROMOTIONS` searches run as `label_ids @> '["PROMOTIONS"]'` — a
   native, indexable operator. SQLite has JSON functions but not the same
   binary JSONB type with containment operators.
2. **`SELECT FOR UPDATE`.** Token refresh (`AuthService.get_valid_credentials`)
   locks the OAuth token row before refreshing it, so two concurrent
   requests can't both try to refresh the same expired token and race each
   other. SQLite's single-writer model makes this pattern awkward.
3. **A real async driver.** `asyncpg` gives FastAPI a native async
   PostgreSQL driver; SQLite's async support (`aiosqlite`) exists but is used
   here only for tests, not production.

## How it works here

*Verified in code (`backend/app/config.py`, `backend/alembic/versions/`).*

PostgreSQL 16 is the default `DATABASE_URL` driver
(`postgresql+asyncpg://...`). SQLite is still accepted by the config
validator (`sqlite` is an allowed prefix) — this is exactly how the test
suite runs, with `aiosqlite` in-memory, avoiding the need for a real database
in CI.

## Example

A user searches `is:unread label:Work` across 30,000 synced emails. This
becomes one indexed SQL query — `is_read = false AND label_ids @> '["Work"]'`
— returning in single-digit milliseconds. Doing the equivalent through the
Gmail API would mean paging through search results at 200–800ms per round
trip.

## Interview question

**Isn't SQLite fine for a single-user local app? Why didn't you just use
that?**

## Short answer

For a strictly single-user, single-process deployment, SQLite would work for
most of InboxOS's features — that's a fair critique, and it's called out
directly rather than dismissed. PostgreSQL was chosen because of the JSONB
containment queries used by label search, `SELECT FOR UPDATE` for safe
concurrent token refresh, and because the schema is already multi-tenant
shaped (every row is scoped by an account foreign key) if this ever became a
multi-user product — SQLite's single-writer model would become a real
constraint at that point, not before.

## Further reading

- [PostgreSQL — JSON Types documentation](https://www.postgresql.org/docs/current/datatype-json.html)
- [PostgreSQL — Explicit Locking (`SELECT FOR UPDATE`)](https://www.postgresql.org/docs/current/explicit-locking.html)
