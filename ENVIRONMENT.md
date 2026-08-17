# Environment Variables

All backend configuration is loaded from `backend/.env`. Copy `backend/.env.example` as a starting point — that file contains comments for every variable.

The frontend has a single optional variable in `frontend/.env.local`.

---

## Backend (`backend/.env`)

### Required — always

| Variable | Description |
|----------|-------------|
| `DATABASE_URL` | PostgreSQL connection string: `postgresql+asyncpg://user:pass@host/db` |
| `JWT_SECRET_KEY` | JWT signing secret. Generate: `python3 -c "import secrets; print(secrets.token_hex(32))"` |
| `OAUTH_TOKEN_ENCRYPTION_KEY` | Fernet key — encrypts OAuth tokens at rest. Generate: `python3 -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"` |
| `AI_SUMMARY_ENCRYPTION_KEY` | Fernet key — encrypts AI summaries at rest. Same command as above. |
| `SNIPPET_ENCRYPTION_KEY` | Fernet key — encrypts email snippets at rest. Same command as above. |

At least one OAuth provider (Gmail **or** Outlook) must be configured.

### Gmail / Google (optional if Outlook is configured)

| Variable | Description |
|----------|-------------|
| `GOOGLE_CLIENT_ID` | OAuth client ID from [Google Cloud Console](https://console.cloud.google.com/apis/credentials) |
| `GOOGLE_CLIENT_SECRET` | OAuth client secret |
| `GOOGLE_REDIRECT_URI` | Must match the redirect URI registered in Google Cloud Console. Default: `http://localhost:8000/api/v1/auth/callback` |

### Outlook / Microsoft (optional if Gmail is configured)

| Variable | Description |
|----------|-------------|
| `OUTLOOK_CLIENT_ID` | Application (client) ID from [Azure App registrations](https://portal.azure.com/#view/Microsoft_AAD_RegisteredApps) |
| `OUTLOOK_CLIENT_SECRET` | Client secret value |
| `OUTLOOK_TENANT_ID` | Tenant ID. Use `common` to support both work and personal Microsoft accounts. |
| `OUTLOOK_REDIRECT_URI` | Must match the redirect URI registered in Azure. Default: `http://localhost:8000/auth/outlook/callback` |

### Optional

| Variable | Default | Description |
|----------|---------|-------------|
| `APP_ENV` | `development` | `development` or `production`. Affects logging format and safety guards. |
| `DEBUG` | `false` | Set `true` to enable Swagger UI at `/docs` and verbose logging. **Never enable in production.** |
| `JWT_ACCESS_TOKEN_EXPIRE_MINUTES` | `15` | Access token lifetime in minutes. |
| `JWT_REFRESH_TOKEN_EXPIRE_DAYS` | `7` | Refresh token lifetime in days. |
| `ALLOWED_ORIGINS` | `["http://localhost:3000"]` | JSON array of CORS-allowed origins. In production, set to your frontend domain. |
| `OLLAMA_BASE_URL` | `http://localhost:11434` | Ollama base URL for AI features. |
| `OLLAMA_MODEL` | `llama3.2` | Ollama model name. |
| `WORKER_POLL_INTERVAL_SECONDS` | `2.0` | How often the background worker polls for pending sync jobs. |
| `WORKER_JOB_TIMEOUT_SECONDS` | `3600` | Maximum time a sync job may run before being considered stuck. |

---

## Frontend (`frontend/.env.local`)

| Variable | Default | Description |
|----------|---------|-------------|
| `BACKEND_URL` | `http://localhost:8000` | Backend base URL used by Next.js API rewrites. Only needed if backend runs on a non-default port or host. |

---

## Generating encryption keys

Each Fernet key must be a unique 32-byte URL-safe base64 string. Run this command once per key — three times total:

```bash
python3 -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

**Never reuse the same key for multiple variables.** Keeping the three keys independent limits the blast radius of a key compromise.

---

## Production checklist

- [ ] `APP_ENV=production`
- [ ] `DEBUG=false`
- [ ] All three Fernet keys are unique and stored securely (not in version control)
- [ ] `JWT_SECRET_KEY` is a strong random value (≥ 32 hex characters)
- [ ] `DATABASE_URL` points to a managed PostgreSQL instance with TLS
- [ ] `ALLOWED_ORIGINS` contains only your production frontend domain
- [ ] `GOOGLE_REDIRECT_URI` and `OUTLOOK_REDIRECT_URI` point to your production backend domain
- [ ] `.env` is in `.gitignore` (it is by default)
