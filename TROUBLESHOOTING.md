# Troubleshooting

Common issues and how to fix them.

---

## Setup and startup

### `npm run setup` fails: "Python 3.12+ required"

The setup script checks `python3 --version`. If your system Python is older:

```bash
# macOS
brew install python@3.12
# Then re-run with the explicit version
python3.12 -m venv backend/.venv
```

Or install via [python.org](https://www.python.org/downloads/).

---

### `npm run dev` fails immediately: "Address already in use"

Something is already running on port 8000 or 3000.

```bash
# Find the process using port 8000
lsof -i :8000
# Kill it
kill -9 <PID>
```

---

### Backend fails to start: "could not connect to server" (PostgreSQL)

PostgreSQL is not running or the `DATABASE_URL` is wrong.

```bash
# macOS: start PostgreSQL
brew services start postgresql@16

# Check DATABASE_URL in backend/.env
# Default for local dev: postgresql+asyncpg://inboxos:inboxos@localhost:5432/inboxos

# Verify the database exists
psql postgres -c "\l" | grep inboxos
```

If the database does not exist, create it:

```bash
psql postgres -c "CREATE USER inboxos WITH PASSWORD 'inboxos';"
psql postgres -c "CREATE DATABASE inboxos OWNER inboxos;"
cd backend && .venv/bin/alembic upgrade head
```

---

### Backend fails: "relation does not exist" (SQLAlchemy)

Alembic migrations have not been applied.

```bash
cd backend && .venv/bin/alembic upgrade head
```

---

### Backend fails: "No module named 'app'"

Run backend commands from inside the `backend/` directory, or prefix with `uv run`:

```bash
# Correct
cd backend && .venv/bin/pytest

# Or use uv from the backend directory
cd backend && uv run python -m pytest
```

---

### Frontend fails: "Cannot find module" after `npm run setup`

Node packages may not have installed correctly.

```bash
cd frontend && npm install
```

---

## OAuth and authentication

### Google sign-in fails: "redirect_uri_mismatch"

The redirect URI in Google Cloud Console does not match the one in `backend/.env`.

1. Check `GOOGLE_REDIRECT_URI` in `backend/.env` — default: `http://localhost:8000/api/v1/auth/callback`
2. In [Google Cloud Console → Credentials](https://console.cloud.google.com/apis/credentials), open your OAuth client and add the exact URI under **Authorized redirect URIs**
3. Save and wait 1–5 minutes for the change to propagate

---

### Google sign-in fails: "Access blocked: This app's request is invalid"

Your Google account is not added as a test user on the OAuth consent screen.

1. Go to [OAuth consent screen → Test users](https://console.cloud.google.com/apis/credentials/consent)
2. Add your Google account email
3. Try signing in again

---

### Microsoft sign-in fails: "AADSTS50011: reply URL does not match"

The redirect URI in Azure is wrong.

1. Go to [Azure Portal → App registrations → Authentication](https://portal.azure.com)
2. Under **Web → Redirect URIs**, add `http://localhost:8000/auth/outlook/callback`
3. Save the changes

---

### Sign-in completes but redirects back to the login page

The JWT secret key is missing or the cookie is not being set.

```bash
# Verify JWT_SECRET_KEY is set in backend/.env
grep JWT_SECRET_KEY backend/.env
```

Generate one if it is missing:

```bash
python3 -c "import secrets; print(secrets.token_hex(32))"
```

---

### "Invalid encryption key" error on startup

One of the three Fernet keys is missing or malformed.

Generate fresh keys:

```bash
python3 -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

Run the command three times and set each output as a distinct key in `backend/.env`:
- `OAUTH_TOKEN_ENCRYPTION_KEY`
- `AI_SUMMARY_ENCRYPTION_KEY`
- `SNIPPET_ENCRYPTION_KEY`

**Note:** Changing an encryption key invalidates all previously encrypted data. If you already have connected accounts, you will need to reconnect them after changing `OAUTH_TOKEN_ENCRYPTION_KEY`.

---

## Sync issues

### Sync runs but no emails appear

1. Check that the Gmail API is enabled in Google Cloud Console ([API Library](https://console.cloud.google.com/apis/library))
2. Check the backend logs for errors after running a sync (`npm run dev` shows backend output)
3. Try forcing a full re-sync: `POST /api/v1/sync/force`

---

### "historyId expired — falling back to full sync"

This is expected behavior. Gmail History API entries expire after ~30 days. InboxOS automatically falls back to a full re-sync when it detects an expired historyId. No action needed.

---

### Emails reappear after being deleted

**Cause:** The `delete` action removes the email from the InboxOS database but not from Gmail (Gmail keeps it in Trash for 30 days). If the sync re-inserted deleted emails before the fix in v1.0.1, they will keep coming back.

**Fix:** Ensure you are running v1.0.1 or later. In the older behavior, the incremental sync would re-fetch label-changed emails and re-insert deleted ones; this is fixed by `get_existing_in_set`.

If you are already on v1.0.1+ and emails still reappear, force a full re-sync:

```bash
# Via API
curl -X POST http://localhost:8000/api/v1/sync/force -H "Cookie: <your session cookie>"

# Or via the sync button with "Force full re-sync" option in the UI
```

---

### Spam count does not match Gmail

Ensured by v1.0.1's stats query fix. If you see a mismatch on an older version, the cause is emails simultaneously tagged SPAM+TRASH being counted twice. Upgrade to v1.0.1+ or manually trigger a full re-sync.

---

### Sync never completes / stays at "running"

The background worker may not be running. `npm run dev` starts the worker, but if you started the backend manually you may need to start it separately:

```bash
cd backend && .venv/bin/python -m worker.main
```

Check for errors in the worker output. A stuck job can be reset by updating the `sync_jobs` table row status to `failed` (allows a new sync to be started).

---

## AI features

### AI features show "Ollama not available"

1. Check that Ollama is installed and running: `ollama list`
2. Verify `OLLAMA_BASE_URL` in `backend/.env` (default: `http://localhost:11434`)
3. Pull the configured model if not present: `ollama pull llama3.2`
4. Check the GET `/api/v1/ai/status` endpoint to see what the backend reports

---

### AI responses are very slow

Large models (e.g., llama3.2 70B) require significant RAM and CPU/GPU. Use a smaller model:

```bash
ollama pull llama3.2:3b  # smaller, faster
```

Update `OLLAMA_MODEL=llama3.2:3b` in `backend/.env` and restart.

---

## Tests

### Tests fail: "no such table" (SQLAlchemy / aiosqlite)

The test suite uses an in-memory SQLite database created fresh per test. This error means a migration model is out of sync with the test setup. Run:

```bash
cd backend && .venv/bin/pytest -v
```

If the error persists, check `tests/conftest.py` for how the test database is initialized.

---

### `npm run check` fails: ruff format errors

```bash
cd backend && .venv/bin/ruff format app/
```

Then re-run `npm run check`.

---

### `npm run type-check` fails: TypeScript errors

Type errors must be fixed before committing. Common causes:
- A new field added to a backend schema but not to `frontend/src/types/index.ts`
- A new `BulkAction` variant added to the backend but not to the `BulkAction` union type in `types/index.ts`

---

## Still stuck?

1. Check the backend logs — `npm run dev` shows structured JSON logs from the backend; search for `"level":"error"` entries
2. Use `GET /health` and `GET /ready` to verify the backend is up and the database is connected
3. Open the browser developer tools Network tab and look at failing API requests
4. Open a [GitHub issue](https://github.com/TahashahedDev/InboxOS/issues) with the error message and steps to reproduce
