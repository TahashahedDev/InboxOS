# Architecture

A technical overview of how InboxOS is built and how its components fit together.

---

## System overview

```
Browser (Next.js 15 — localhost:3000)
    │
    │  HTTP (fetch via Next.js rewrites → /api/* → localhost:8000)
    ▼
FastAPI (localhost:8000)
    │
    ├── SQLAlchemy async ──► PostgreSQL (localhost:5432)
    │
    └── httpx ──────────────► Gmail API  (accounts.google.com / gmail.googleapis.com)
                          ──► Microsoft Graph API  (graph.microsoft.com)
                          ──► Ollama  (localhost:11434)

Background Worker (separate process)
    │
    └── polls sync_jobs table ──► executes full / incremental sync
```

---

## Backend

**Stack:** Python 3.12 · FastAPI · SQLAlchemy 2 (async) · asyncpg · PostgreSQL · Alembic · structlog · python-jose · cryptography (Fernet) · httpx · google-api-python-client

### Module layout

```
backend/app/
├── accounts/      GET /accounts — list connected providers for the current user
├── ai/            Ollama integration: summarize, draft reply, improve, NL search, suggest labels
├── auth/          OAuth 2.0 flows (Google + Microsoft), JWT session management, token refresh
├── config.py      Pydantic Settings — reads all env vars once at startup
├── core/
│   ├── exceptions.py    InboxOSError hierarchy + FastAPI exception handlers
│   ├── logging.py       structlog configuration (JSON in production, colored in dev)
│   ├── middleware.py     RequestIDMiddleware — attaches x-request-id to every request
│   └── security.py      JWT signing/verification, password hashing helpers
├── db/
│   └── session.py       SQLAlchemy async engine + AsyncSessionLocal factory
├── dependencies.py      FastAPI dependency: get_db, get_current_user, get_current_gmail_account
├── emails/
│   ├── constants.py     GMAIL_LABEL_MAP, DB_FIELD_MAP — bulk action ↔ label/field mappings
│   ├── labels.py        compute_label_flags() — single source of truth for label flag logic
│   ├── models.py        SQLAlchemy Email model
│   ├── repository.py    Database queries (list, stats, upsert_batch, bulk_update_labels, …)
│   ├── router.py        /emails/* HTTP endpoints
│   ├── schemas.py       Pydantic request/response schemas
│   └── service.py       Bulk action orchestration (calls provider API then updates DB)
├── gmail/         GET /gmail/labels — list Gmail labels
├── main.py        FastAPI app factory + lifespan startup banner
├── outlook/       GET /outlook/folders — list Outlook folders
├── providers/
│   ├── gmail_provider.py     GmailProvider — wraps google-api-python-client
│   ├── outlook_provider.py   OutlookProvider — wraps Microsoft Graph via httpx
│   └── fake_provider.py      FakeEmailProvider — used in tests (no network)
├── rules/         Condition-based automation rules engine
└── sync/
    ├── models.py        SyncJob SQLAlchemy model
    ├── router.py        /sync/* HTTP endpoints
    ├── service.py       Gmail sync: full + incremental (History API)
    └── outlook_service.py  Outlook sync: full + incremental (delta queries)
```

### Request lifecycle

1. Next.js rewrites `/api/*` → `http://localhost:8000/api/*`
2. `RequestIDMiddleware` attaches a UUID to the request context
3. FastAPI resolves dependencies: `get_db` opens an async SQLAlchemy session; `get_current_user` verifies the JWT cookie
4. The router handler calls the service layer, which calls the repository or provider
5. The session is committed and closed in the dependency teardown

### Authentication

- **Google OAuth**: Authorization Code + PKCE. State is a signed JWT stored in an HttpOnly cookie — no server-side session table.
- **Microsoft OAuth**: Same pattern; `OUTLOOK_TENANT_ID=common` supports both work and personal accounts.
- **JWT sessions**: Short-lived access tokens (15 min default) + long-lived refresh tokens (7 days). Refresh tokens are rotated on every use with `SELECT FOR UPDATE` to prevent concurrent refresh races.
- **Token storage**: All OAuth tokens are encrypted at rest with a dedicated Fernet key (`OAUTH_TOKEN_ENCRYPTION_KEY`) before being written to PostgreSQL.

### Three-tier encryption

Three independent Fernet keys prevent a single key compromise from exposing all sensitive data:

| Key | Protects |
|-----|---------|
| `OAUTH_TOKEN_ENCRYPTION_KEY` | Google + Microsoft OAuth tokens |
| `AI_SUMMARY_ENCRYPTION_KEY` | AI-generated email summaries |
| `SNIPPET_ENCRYPTION_KEY` | Cached email snippets |

### Label flag single source of truth

`app/emails/labels.py:compute_label_flags(label_ids)` is the canonical function for converting a `label_ids` list to boolean flags (`is_inbox`, `is_spam`, `is_read`, `is_starred`, `is_important`). All three sync paths — Gmail full sync, Gmail incremental sync, and Outlook sync — call it. The `is_inbox` rule explicitly excludes TRASH and SPAM to match Gmail's folder count behavior.

---

## Sync engine

### Gmail

**Full sync** (runs once on first connect, or on forced re-sync):
1. Fetch all message IDs from the Gmail API (paginated)
2. Batch-fetch message metadata (headers + labels)
3. Upsert into PostgreSQL using `ON CONFLICT (gmail_message_id) DO UPDATE`
4. Record `historyId` for subsequent incremental syncs
5. Phase 4b: re-fetch emails that have stale SPAM/TRASH labels in the DB but appear in the Gmail inbox

**Incremental sync** (runs every 10 minutes in an active browser session, plus on every manual trigger):
1. Call `users.history.list` since the last `historyId`
2. Process message additions, deletions, and label changes
3. For label changes: filter candidates through `get_existing_in_set` to skip permanently deleted message IDs, then re-fetch and upsert
4. On `historyId` expiry (> ~30 days old): fall back to a full re-sync

**Permanent delete behavior**: When a user permanently deletes an email via InboxOS, the DB row is removed immediately. Gmail keeps the message in Trash for 30 days; the incremental sync skips it because `get_existing_in_set` only returns IDs that still exist in the InboxOS DB.

### Outlook

- Full sync: fetches all messages via Microsoft Graph with `$select` for only required fields
- Incremental sync: uses Graph delta queries (`$deltaToken`) — fetches only changed messages since last sync
- Label normalization: `_build_label_ids` in `outlook_provider.py` synthesizes `INBOX`, `UNREAD`, `STARRED`, and `TRASH` from Graph API response fields, so the same `compute_label_flags` function works for both providers

### Background worker

`worker/main.py` is a separate process that polls the `sync_jobs` table. It runs independently of the HTTP server so long-running full syncs do not block API responses. In development, `npm run dev` starts the worker automatically.

---

## Frontend

**Stack:** Next.js 15 (App Router) · React 19 · TypeScript · Tailwind CSS 3 · Framer Motion · Lucide React · next-themes

### Directory layout

```
frontend/src/
├── app/
│   ├── dashboard/
│   │   ├── page.tsx          Overview / stats dashboard
│   │   ├── inbox/page.tsx    Inbox email list
│   │   ├── trash/page.tsx    Trash folder
│   │   ├── labels/page.tsx   Gmail Labels / Outlook Folders
│   │   ├── rules/page.tsx    Automation rules
│   │   ├── ai/page.tsx       AI assistant
│   │   ├── settings/page.tsx Account settings
│   │   └── dev/page.tsx      Dev diagnostics (development only)
│   ├── layout.tsx            Root layout: ThemeProvider, SidebarProvider
│   └── page.tsx              Landing / login page
├── components/
│   ├── dashboard/
│   │   ├── EmailTable.tsx    Paginated email list with bulk selection and actions
│   │   ├── Sidebar.tsx       Navigation sidebar (collapsible on desktop, slide-in on mobile)
│   │   ├── TopBar.tsx        Sync status, user menu, compose button
│   │   ├── ComposeWindow.tsx New email composer with CC/BCC
│   │   └── SyncProgress.tsx  Per-phase sync progress stepper
│   └── ui/                   Button, Badge, Avatar, Skeleton, Dialog, Toast, CommandPalette, …
├── context/
│   └── AccountContext.tsx    Selected account ID + provider switching (shared across all dashboard pages)
├── hooks/
│   ├── useAuth.ts            Current user + connected accounts (SWR-based)
│   ├── useEmails.ts          Paginated email list with filters (subscribes to invalidateAll)
│   ├── useSync.ts            Start sync, poll job status, call onComplete callback
│   ├── useDashboardStats.ts  Inbox/Spam/Trash/Unread counts (subscribes to invalidateAll)
│   └── useRules.ts           Rule list CRUD
├── lib/
│   ├── api.ts                Typed fetch client with automatic token refresh and retry
│   └── syncEvents.ts         invalidateAll() pub/sub — triggers refetch across all subscribed hooks
└── types/
    └── index.ts              All shared TypeScript interfaces
```

### Data flow

- All API calls go through `lib/api.ts`, which handles 401 → token refresh → retry automatically
- `invalidateAll()` in `lib/syncEvents.ts` is the coordination point: after a bulk action or sync completes, it fires a custom event that `useEmails` and `useDashboardStats` listen to, triggering a fresh fetch. There is no global state library (no Redux, no Zustand) — each hook manages its own fetch state.
- `AccountContext` holds the currently selected account ID. All hooks accept `account_id` to scope queries to one provider.

### Theme

`next-themes` manages dark / light / system mode. The initial theme is applied via an inline script in `layout.tsx` before React hydrates, preventing a flash. Tailwind's `dark:` variant is used throughout.

---

## Database schema

Managed by Alembic. Migration files live in `backend/alembic/versions/`.

Key tables:

| Table | Purpose |
|-------|---------|
| `users` | Authenticated users |
| `gmail_accounts` | Connected Gmail accounts (OAuth tokens, historyId) |
| `outlook_accounts` | Connected Outlook accounts (OAuth tokens, deltaToken) |
| `emails` | Unified email store; `label_ids` is a JSONB array |
| `sync_jobs` | Sync job queue polled by the worker |
| `rules` | Automation rule definitions (conditions + actions as JSONB) |

The `emails.label_ids` JSONB column stores the raw label array (e.g. `["INBOX", "UNREAD"]`). Boolean flag columns (`is_inbox`, `is_read`, `is_starred`, `is_important`) are derived from `label_ids` via `compute_label_flags` at upsert time and stored for query performance.

---

## CI

GitHub Actions (`.github/workflows/ci.yml`) runs on every push and pull request:

1. `ruff check` — Python linting
2. `ruff format --check` — Python format check
3. `pytest -q` — 99 backend tests against SQLite in-memory
4. `tsc --noEmit` — TypeScript type check
5. `eslint --max-warnings 0` — Frontend linting
6. `next build` — Production build

All steps must pass before a PR can be merged.
