# Setup Guide

Complete setup instructions for InboxOS from a fresh clone or ZIP download.

---

## Prerequisites

| Tool | Minimum version | Install |
|------|-----------------|---------|
| Python | **3.12** | [python.org](https://www.python.org/downloads/) or `brew install python@3.12` |
| Node.js | **18** | [nodejs.org](https://nodejs.org/) or `brew install node` |
| PostgreSQL | **14** | [postgresql.org](https://www.postgresql.org/download/) or `brew install postgresql@16` |

> **Quick macOS install:** `brew install python@3.12 node postgresql@16`

---

## 1 — Install dependencies

From the repository root:

```bash
npm run setup
```

This script (`scripts/setup.sh`) does three things:
1. Creates `backend/.venv` (Python virtual environment)
2. Installs Python packages from `backend/pyproject.toml` including dev tools
3. Installs Node packages for the frontend (`frontend/node_modules`)

---

## 2 — Set up the database

### Option A — Local PostgreSQL (recommended for development)

```bash
# macOS: start the service if not already running
brew services start postgresql@16

# Create the role and database
psql postgres -c "CREATE USER inboxos WITH PASSWORD 'inboxos';"
psql postgres -c "CREATE DATABASE inboxos OWNER inboxos;"
```

### Option B — Docker (PostgreSQL only)

```bash
docker compose up postgres -d
# PostgreSQL is available at localhost:5432 with credentials inboxos/inboxos
```

### Option C — Docker (full stack: PostgreSQL + backend + worker)

```bash
cp backend/.env.example backend/.env
# Fill in backend/.env (see Section 3)
docker compose up
```

The Docker compose file does **not** include a frontend container — run the frontend with `npm run dev` separately.

---

## 3 — Configure environment variables

```bash
cp backend/.env.example backend/.env
```

Open `backend/.env` and fill in the required values.

### Required keys

Generate the three Fernet encryption keys (run the command three times, once per key):

```bash
python3 -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

Generate the JWT secret:

```bash
python3 -c "import secrets; print(secrets.token_hex(32))"
```

Set these in `backend/.env`:

```env
OAUTH_TOKEN_ENCRYPTION_KEY=<key 1>
AI_SUMMARY_ENCRYPTION_KEY=<key 2>
SNIPPET_ENCRYPTION_KEY=<key 3>
JWT_SECRET_KEY=<jwt secret>
DATABASE_URL=postgresql+asyncpg://inboxos:inboxos@localhost:5432/inboxos
```

You must configure at least one email provider (Gmail **or** Outlook) — see Sections 4 and 5.

### Frontend environment

```bash
cp frontend/.env.local.example frontend/.env.local
```

The only variable is `BACKEND_URL` (default: `http://localhost:8000`). No changes needed for local development.

---

## 4 — Gmail OAuth setup

1. Go to [Google Cloud Console → Credentials](https://console.cloud.google.com/apis/credentials)
2. **Create → OAuth 2.0 Client ID → Web application**
3. Under **Authorized redirect URIs**, add: `http://localhost:8000/api/v1/auth/callback`
4. Go to **APIs & Services → Library** and enable the **Gmail API**
5. Go to **OAuth consent screen → Test users** and add your Google account
6. Copy **Client ID** and **Client Secret** to `backend/.env`:

```env
GOOGLE_CLIENT_ID=<your client id>
GOOGLE_CLIENT_SECRET=<your client secret>
```

---

## 5 — Microsoft Outlook OAuth setup

1. Go to [Azure Portal → App registrations](https://portal.azure.com/#view/Microsoft_AAD_RegisteredApps)
2. **New registration** — set **Supported account types** to *Accounts in any organizational directory and personal Microsoft accounts*
3. Under **Authentication**, add a **Web** redirect URI: `http://localhost:8000/auth/outlook/callback`
4. Under **Certificates & secrets**, create a **New client secret** — copy the value immediately
5. Under **API permissions**, add delegated permissions: `Mail.ReadWrite`, `Mail.Send`, `User.Read`, `offline_access`
6. Copy **Application (client) ID** and the secret value to `backend/.env`:

```env
OUTLOOK_CLIENT_ID=<application client id>
OUTLOOK_CLIENT_SECRET=<client secret value>
```

---

## 6 — Run database migrations

```bash
cd backend && .venv/bin/alembic upgrade head && cd ..
```

Or if running inside Docker:

```bash
docker compose exec backend alembic upgrade head
```

---

## 7 — Start the application

```bash
npm run dev
```

This starts both services with prefixed log output:

| Service | URL |
|---------|-----|
| Frontend (Next.js) | http://localhost:3000 |
| Backend (FastAPI) | http://localhost:8000 |
| API docs (Swagger) | http://localhost:8000/docs *(requires `DEBUG=true`)* |

Press `Ctrl+C` to stop both.

---

## 8 — Connect your email

Open http://localhost:3000 and click **Connect Google** or **Connect Outlook**.

After connecting, InboxOS runs a full sync automatically. The sync progress bar shows each phase. Subsequent syncs are incremental (Gmail History API / Outlook delta queries) and run every 10 minutes in the browser session.

---

## 9 — Optional: AI features via Ollama

AI features (summarize, draft reply, improve writing, natural-language search) require [Ollama](https://ollama.com) running locally.

```bash
# Install Ollama from https://ollama.com
ollama pull llama3.2
```

The backend defaults to `http://localhost:11434` with model `llama3.2`. Override in `backend/.env`:

```env
OLLAMA_BASE_URL=http://localhost:11434
OLLAMA_MODEL=llama3.2
```

If Ollama is not running, all other features work normally — only AI-specific buttons show an error.

---

## Useful development commands

All commands run from the repository root.

| Command | What it does |
|---------|--------------|
| `npm run dev` | Start backend + frontend |
| `npm run check` | Run all quality checks: ruff + pytest + tsc + eslint |
| `npm run test` | Backend tests only (SQLite in-memory — no PostgreSQL needed) |
| `npm run type-check` | TypeScript type check |
| `npm run lint` | Ruff (Python) + ESLint (TypeScript) |
| `npm run build` | Production Next.js build |
| `npm run health` | Ping backend health endpoint |
| `npm run clean` | Remove `.next`, `__pycache__`, `.pytest_cache` |

### Backend-only commands

```bash
cd backend

# Run tests with coverage
.venv/bin/pytest -v --cov=app

# Apply a new migration
.venv/bin/alembic revision --autogenerate -m "description"
.venv/bin/alembic upgrade head

# Lint and format
.venv/bin/ruff check app/
.venv/bin/ruff format app/
```
