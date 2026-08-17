# Security Policy

## Supported versions

Security fixes are applied to the latest release only.

| Version | Supported |
|---------|-----------|
| 1.x (latest) | ✅ |
| Older releases | ❌ |

## Reporting a vulnerability

**Do not open a public GitHub issue for security vulnerabilities.**

Report via one of these channels:

- **GitHub Security Advisories** (preferred): [Report a vulnerability](https://github.com/TahashahedDev/InboxOS/security/advisories/new)
- **Email**: reach out via the contact on the GitHub profile

Please include:

- A description of the vulnerability and affected component
- Steps to reproduce
- Potential impact
- A suggested fix (optional)

We aim to acknowledge reports within **48 hours** and provide a resolution timeline within **7 days**.

## Security design

### Three-tier encryption

All sensitive data stored in PostgreSQL is encrypted at rest using [Fernet symmetric encryption](https://cryptography.io/en/latest/fernet/). Three independent keys are used so that compromising one key does not expose the others:

| Key | Data protected |
|-----|---------------|
| `OAUTH_TOKEN_ENCRYPTION_KEY` | Google and Microsoft OAuth access and refresh tokens |
| `AI_SUMMARY_ENCRYPTION_KEY` | AI-generated email summaries cached in the DB |
| `SNIPPET_ENCRYPTION_KEY` | Email snippet previews cached in the DB |

### Session management

- **HttpOnly cookies** — Session tokens (`access_token`, `refresh_token`) are stored in `HttpOnly; Secure; SameSite=Lax` cookies. They are never accessible to JavaScript.
- **Short-lived access tokens** — Access tokens expire after 15 minutes (configurable via `JWT_ACCESS_TOKEN_EXPIRE_MINUTES`).
- **Refresh token rotation** — Refresh tokens are rotated on every use. The previous token is immediately invalidated.
- **`SELECT FOR UPDATE`** — Token refresh uses row-level pessimistic locking to prevent concurrent refresh races from issuing duplicate valid tokens.

### OAuth security

- **PKCE** — Authorization Code flow with PKCE. The `state` parameter is a signed JWT stored in an HttpOnly cookie; no server-side session table is required.
- **No secrets in browser** — `GOOGLE_CLIENT_ID` / `GOOGLE_CLIENT_SECRET` and `OUTLOOK_CLIENT_ID` / `OUTLOOK_CLIENT_SECRET` live only in the backend environment. They are never sent to or stored in the frontend.

### Other

- **No secrets in code** — All sensitive values are loaded from environment variables. `.env` is in `.gitignore`. The `.env.example` file contains no real values.
- **Security headers** — All API responses include `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: strict-origin-when-cross-origin`, and `Permissions-Policy`.
- **CORS** — Cross-origin requests are restricted to the `ALLOWED_ORIGINS` list in `backend/.env`.

## Scope

**In scope:**

- Authentication and session management vulnerabilities
- OAuth token handling weaknesses
- Encryption implementation issues
- SQL injection, XSS, CSRF, SSRF, or other OWASP Top 10 issues
- Insecure direct object references (accessing another user's emails)
- Secrets accidentally committed to the repository

**Out of scope:**

- Vulnerabilities in third-party dependencies — report these to the upstream project
- Theoretical vulnerabilities without a working proof of concept
- Social engineering attacks
- Denial-of-service attacks against a self-hosted instance
