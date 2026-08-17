# InboxOS

**Unified Gmail and Microsoft Outlook inbox with local AI.** InboxOS syncs both providers into one interface, automatically classifies every email, and runs its AI features locally via [Ollama](https://ollama.com) — no external AI API keys, and email content never leaves your own infrastructure for AI processing. (Gmail/Outlook API calls themselves are, necessarily, external — see [PRIVACY.md](PRIVACY.md).)

[![CI](https://github.com/TahashahedDev/InboxOS/actions/workflows/ci.yml/badge.svg)](https://github.com/TahashahedDev/InboxOS/actions/workflows/ci.yml)
[![License: Proprietary](https://img.shields.io/badge/License-Proprietary-red.svg)](LICENSE)

**Copyright © 2026 Taha Shahed. All rights reserved.** This repository is publicly visible for portfolio, evaluation, and educational review — see [License & Usage](#license--usage) below.

**Docs:** [Setup](SETUP.md) · [Architecture](ARCHITECTURE.md) · [Engineering Guide](docs/ENGINEERING_GUIDE.md) · [API Reference](API.md) · [Privacy](PRIVACY.md) · [Terms](TERMS.md) · [Security](.github/SECURITY.md) · [Changelog](CHANGELOG.md)

---

## Features

- **Dual-provider** — Gmail and Microsoft Outlook in one interface, with account switcher
- **Full + incremental sync** — Gmail History API and Outlook delta queries for efficient updates
- **Smart Categories** — Jobs, Finance, Travel, Newsletters auto-detected via pattern matching
- **Bulk Actions** — Archive, trash, restore, star, mark read/unread, apply labels — on up to 1,000 emails at once
- **Trash Folder** — Dedicated Trash view with restore-from-trash and permanent delete; items expire from Gmail after 30 days
- **Automation Rules** — Condition-based rules with simulate + dry-run before applying
- **AI Assist (local)** — Summarize, draft reply, improve tone, natural-language search via Ollama
- **Compose + Reply** — Full compose window with CC/BCC, reply-all, thread view
- **Dark / Light / System theme** — No flash, persisted preference

---

## Quick Start

### Prerequisites

| Tool | Version |
|------|---------|
| Python | **3.12+** |
| Node.js | **18+** |
| PostgreSQL | **14+** |

> **macOS shortcut:** `brew install python@3.12 node postgresql@16`

### 1 — Clone and install

```bash
git clone https://github.com/TahashahedDev/InboxOS.git
cd InboxOS
npm run setup
```

### 2 — Configure environment

```bash
cp backend/.env.example backend/.env
# Open backend/.env and fill in your credentials (see Environment Variables below)
```

### 3 — Create the database

```bash
# Start PostgreSQL if not running:
brew services start postgresql@16  # macOS
# Or: docker compose up postgres -d

# Create user + database:
psql postgres -c "CREATE USER inboxos WITH PASSWORD 'inboxos';"
psql postgres -c "CREATE DATABASE inboxos OWNER inboxos;"

# Run migrations:
cd backend && .venv/bin/alembic upgrade head && cd ..
```

### 4 — Start

```bash
npm run dev
# Backend  → http://localhost:8000
# Frontend → http://localhost:3000
# Press Ctrl+C to stop both
```

### 5 — Connect your email

Open `http://localhost:3000` → **Connect Google** or **Connect Outlook**.

---

## Development Commands

All commands run from the repo root.

| Command | What it does |
|---------|-------------|
| `npm run setup` | One-time install: Python venv + Node deps |
| `npm run dev` | Start backend + frontend with prefixed logs |
| `npm run stop` | Stop both services |
| `npm run restart` | Stop then start |
| `npm run build` | Production build (Next.js) |
| `npm run check` | Ruff + pytest + tsc + ESLint in sequence |
| `npm run lint` | Ruff (Python) + ESLint (TypeScript) |
| `npm run test` | pytest (backend) |
| `npm run type-check` | tsc --noEmit (frontend) |
| `npm run health` | Ping backend health endpoint |
| `npm run clean` | Remove .next, __pycache__, .pytest_cache |

---

## Environment Variables

### `backend/.env`

| Variable | Required | Description |
|----------|----------|-------------|
| `DATABASE_URL` | ✅ | `postgresql+asyncpg://user:pass@host/db` |
| `JWT_SECRET_KEY` | ✅ | JWT signing secret — `openssl rand -hex 32` |
| `OAUTH_TOKEN_ENCRYPTION_KEY` | ✅ | Fernet key for OAuth tokens |
| `AI_SUMMARY_ENCRYPTION_KEY` | ✅ | Fernet key for AI summaries |
| `SNIPPET_ENCRYPTION_KEY` | ✅ | Fernet key for email snippets |
| `GOOGLE_CLIENT_ID` | ✅* | Google OAuth client ID |
| `GOOGLE_CLIENT_SECRET` | ✅* | Google OAuth client secret |
| `OUTLOOK_CLIENT_ID` | ✅* | Azure app client ID |
| `OUTLOOK_CLIENT_SECRET` | ✅* | Azure app client secret |
| `APP_ENV` | — | `development` / `production` (default: `development`) |
| `DEBUG` | — | Enables Swagger UI at `/docs` (default: `false`) |
| `OLLAMA_BASE_URL` | — | Ollama URL (default: `http://localhost:11434`) |
| `OLLAMA_MODEL` | — | Model name (default: `llama3.2`) |
| `ALLOWED_ORIGINS` | — | JSON array of allowed CORS origins |

*At least one provider (Gmail **or** Outlook) must be configured.

**Generate the three Fernet keys** (run three times, one key per variable):

```bash
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

---

## OAuth Setup

### Google (Gmail)

1. [Google Cloud Console → Credentials](https://console.cloud.google.com/apis/credentials) → **Create → OAuth 2.0 Client ID → Web application**
2. Authorized redirect URI: `http://localhost:8000/api/v1/auth/callback`
3. Enable the **Gmail API** in the API Library
4. Add your Google account as a **test user** in the OAuth consent screen
5. Copy **Client ID** and **Client Secret** → `backend/.env`

### Microsoft (Outlook)

1. [Azure Portal → App registrations](https://portal.azure.com/#view/Microsoft_AAD_RegisteredApps) → **New registration**
2. Authentication → **Web** redirect URI: `http://localhost:8000/auth/outlook/callback`
3. Certificates & secrets → **New client secret**
4. API permissions → add: `Mail.ReadWrite`, `Mail.Send`, `User.Read`, `offline_access`
5. Copy **Application (client) ID** and secret → `backend/.env`

---

## Architecture

```
InboxOS/
├── backend/                   FastAPI + SQLAlchemy (async) + PostgreSQL
│   ├── app/
│   │   ├── auth/              OAuth 2.0 (Google + Microsoft), JWT sessions
│   │   ├── accounts/          GET /accounts — list connected providers
│   │   ├── emails/            Unified email model, repository, service, bulk actions
│   │   ├── gmail/             Gmail labels API
│   │   ├── outlook/           Outlook folder management API
│   │   ├── sync/              Full + incremental sync (Gmail History + Outlook delta)
│   │   ├── providers/         GmailProvider, OutlookProvider, FakeEmailProvider (tests)
│   │   ├── ai/                Ollama integration (summarize, draft, improve, NL search)
│   │   ├── rules/             Condition-based automation rules engine
│   │   ├── core/              Exceptions, structured logging, middleware, security
│   │   └── db/                SQLAlchemy async engine + session management
│   ├── alembic/               Database migrations (001–008)
│   ├── tests/                 99 tests — unit + integration (SQLite in-memory)
│   └── worker/                Background sync worker process
├── frontend/                  Next.js 15 (App Router) + Tailwind CSS
│   └── src/
│       ├── app/               Route pages: landing, dashboard, settings, inbox, labels, rules, AI
│       ├── components/
│       │   ├── dashboard/     Sidebar, TopBar, EmailTable, SyncProgress, ComposeWindow, …
│       │   └── ui/            Button, Badge, Avatar, Skeleton, Dialog, Toast, Icons
│       ├── context/           AccountContext — selected account + provider switching
│       ├── hooks/             useAuth, useEmails, useSync, useDashboardStats, useRules, …
│       ├── lib/               api.ts (typed fetch client with retry + token refresh)
│       └── types/             Shared TypeScript interfaces
├── scripts/                   dev, setup, stop, restart, check, clean, health (bash + PS1)
├── docker-compose.yml         PostgreSQL + backend + worker for local development
└── package.json               Root scripts (dev, setup, check, build, test, …)
```

### Request flow

```
Browser → Next.js (3000)
            ↓ fetch /api/v1/...
         FastAPI (8000)
            ↓ SQLAlchemy async
         PostgreSQL
            ↓ httpx
         Gmail API / Microsoft Graph API
```

### Sync architecture

- **Full sync**: fetches all message IDs → batches → stores metadata. Runs once on first connect.
- **Incremental sync**: Gmail uses History API (changes since last `historyId`); Outlook uses Graph delta queries. The browser session auto-triggers an incremental sync every 10 minutes, plus on every manual trigger.
- **Worker**: Background process polls for pending sync jobs and executes them asynchronously.

---

## API Reference

Swagger UI: `http://localhost:8000/docs` (requires `DEBUG=true` in `backend/.env`).

### Health

| Method | Path | Description |
|--------|------|-------------|
| GET | `/health` | Liveness probe |
| GET | `/ready` | Readiness probe (checks DB) |
| GET | `/metrics` | Uptime, version, provider status |

### Auth (`/api/v1/auth`)

| Method | Path | Description |
|--------|------|-------------|
| GET | `/auth/google` | Begin Google OAuth flow |
| GET | `/auth/callback` | Google OAuth callback |
| GET | `/auth/outlook` | Begin Microsoft OAuth flow |
| GET | `/auth/me` | Current user + connected accounts |
| POST | `/auth/refresh` | Rotate session tokens |
| POST | `/auth/logout` | Revoke session |
| DELETE | `/auth/gmail/disconnect` | Disconnect Gmail |
| DELETE | `/auth/outlook/disconnect` | Disconnect Outlook |

### Accounts (`/api/v1/accounts`)

| Method | Path | Description |
|--------|------|-------------|
| GET | `/accounts` | List all connected email accounts |

### Emails (`/api/v1/emails`)

All endpoints accept `?account_id=<uuid>` to scope to one provider; omit for All Accounts.

| Method | Path | Description |
|--------|------|-------------|
| GET | `/emails` | List emails (paginated, filterable, searchable) |
| GET | `/emails/stats` | Counts by category |
| GET | `/emails/search-suggestions` | Autocomplete for search operators |
| GET | `/emails/:id` | Email metadata |
| GET | `/emails/:id/body` | Full email body (HTML/plain) |
| GET | `/emails/:id/thread` | Full conversation thread |
| GET | `/emails/:id/attachment/:att_id` | Download email attachment |
| POST | `/emails/bulk` | Bulk action (up to 1,000 emails) |
| POST | `/emails/:id/action` | Single-email action |
| POST | `/emails/send` | Send a new email |
| POST | `/emails/:id/reply` | Reply to an email |

### Sync (`/api/v1/sync`)

| Method | Path | Description |
|--------|------|-------------|
| POST | `/sync/start` | Gmail sync (auto: incremental or full) |
| POST | `/sync/incremental` | Force Gmail incremental sync |
| POST | `/sync/force` | Force Gmail full re-sync |
| GET | `/sync/status` | Gmail sync job status |
| POST | `/sync/outlook/start` | Outlook sync (auto) |
| POST | `/sync/outlook/force` | Force Outlook full re-sync |
| GET | `/sync/outlook/status` | Outlook sync job status |

---

## Testing

```bash
# All checks (lint + types + tests):
npm run check

# Backend tests only (SQLite — no PostgreSQL required):
npm run test

# Frontend type-check:
npm run type-check

# Verbose backend tests:
cd backend && .venv/bin/pytest -v
```

The test suite uses an in-memory SQLite database via `aiosqlite`. No real email credentials or network access needed.

---

## Security

See [SECURITY.md](.github/SECURITY.md) for the vulnerability reporting process.

Key design decisions:
- **3-tier Fernet encryption** — OAuth tokens, AI summaries, and email snippets use three independent encryption keys so compromising one key does not expose the others
- **PKCE OAuth** — State is stored in a signed JWT HttpOnly cookie; no server-side session table needed
- **Refresh token rotation** — Tokens are rotated on every use and the old token is immediately invalidated
- **SELECT FOR UPDATE** — Prevents token refresh race conditions under concurrent requests

---

## Docker

PostgreSQL + backend + worker via Docker Compose (no frontend container — run `npm run dev` for frontend in development):

```bash
cp backend/.env.example backend/.env
# Fill in backend/.env

docker compose up
# PostgreSQL  → localhost:5432
# Backend     → http://localhost:8000
```

Run migrations inside the container:

```bash
docker compose exec backend alembic upgrade head
```

---

## Deployment

> This guide is for self-hosted production deployments.

1. Set `APP_ENV=production` and `DEBUG=false` in `backend/.env`
2. Use a managed PostgreSQL (Supabase, Neon, RDS, etc.)
3. Set `ALLOWED_ORIGINS` to your production frontend domain
4. Run `alembic upgrade head` during every deploy
5. Serve FastAPI behind a reverse proxy (nginx / Caddy) with TLS termination
6. Build the frontend: `npm run build` in `frontend/` → deploy to Vercel, Netlify, or `next start`
7. Set `BACKEND_URL` (used by Next.js rewrites in `next.config.ts`) to the backend's URL if frontend and backend are on different hosts

---

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md).

Short version: fork → `npm run setup` → branch → change → `npm run check` → PR.

---

## License & Usage

**Copyright © 2026 Taha Shahed. All rights reserved.**

InboxOS is proprietary software. This repository is publicly visible on GitHub for **portfolio, evaluation, and educational review purposes only**. No license is granted to copy, modify, redistribute, sublicense, publish, sell, or create derivative works from this source code without prior written permission from Taha Shahed (tahashahed88@gmail.com).

See [LICENSE](LICENSE) for the full notice, [TERMS.md](TERMS.md) for usage terms, and [PRIVACY.md](PRIVACY.md) for how the application handles data.
