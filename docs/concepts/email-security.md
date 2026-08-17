# Email Security in InboxOS

## In simple words

This is the set of mechanisms that keep OAuth tokens, session tokens, and
user data safe even if part of the system is compromised — encrypted storage,
tamper-proof sessions, and the assumption that any single layer might fail.

## Why InboxOS uses it

InboxOS holds credentials (OAuth tokens) that grant read/write access to a
user's real inbox. A leak of those tokens is equivalent to a full account
compromise. The security model is built around minimizing what a database
leak, a stolen cookie, or a network intercept actually gets an attacker.

## How it works here

*Verified in code (`backend/app/core/security.py`, `backend/app/core/middleware.py`, `backend/app/auth/service.py`).*

- **Three independent Fernet keys** encrypt three different sensitivity
  tiers: `OAUTH_TOKEN_ENCRYPTION_KEY` (Gmail/Outlook access + refresh
  tokens), `AI_SUMMARY_ENCRYPTION_KEY` (AI-generated summaries),
  `SNIPPET_ENCRYPTION_KEY` (cached snippets). Fernet is AES-128-CBC +
  HMAC-SHA256 — authenticated encryption, so a tampered ciphertext raises
  `InvalidToken` rather than decrypting to garbage.
- **Refresh tokens are never stored raw.** Only a SHA-256 hash goes into
  `session_tokens`; the raw value exists only in the user's HttpOnly cookie.
  A database leak yields hashes that can't be replayed.
- **Refresh token rotation.** Every successful `/auth/refresh` call revokes
  the old refresh token and issues a new one (`AuthService.refresh_session`)
  — a stolen refresh token that gets used once by its legitimate owner
  invalidates itself for an attacker holding a copy, though only after the
  legitimate use happens.
- **`SELECT FOR UPDATE`** serializes concurrent OAuth token refreshes — see
  [Async and Concurrency](async-and-concurrency.md).
- **Security response headers** on every response:
  `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`,
  `Referrer-Policy: strict-origin-when-cross-origin`,
  `Permissions-Policy: camera=(), microphone=(), geolocation=()`, and
  `Strict-Transport-Security` when `DEBUG` is off.
- **Per-IP rate limiting** on auth endpoints — see
  [Rate Limiting](rate-limiting.md) (in-memory, single-process only).
- **User-scoped queries.** Every email/label/rule query filters by
  `gmail_account_id` or `outlook_account_id` belonging to the authenticated
  user — there is no endpoint that accepts a raw email ID without also
  checking account ownership.

**Not currently implemented / honest gaps:**
- No server-side JWT blacklist for *access* tokens — a stolen access token
  remains valid until its 15-minute expiry, even if the refresh token is
  revoked in the same instant. This is an accepted trade-off of stateless
  JWTs; the short expiry bounds the exposure window.
- Rate limiting doesn't survive multi-process deployment (see
  [Rate Limiting](rate-limiting.md)).

## Example

An attacker gains read access to the PostgreSQL database. They see
`access_token_enc` as encrypted bytes (useless without the Fernet key, which
lives only in environment variables, not the database) and `token_hash` as
a SHA-256 hash (useless without the original random value). Neither
artifact alone lets them impersonate a session or call the Gmail API.

## Interview question

**If your database leaks but your `.env` file doesn't, what can the
attacker actually do?**

## Short answer

Nothing directly — the OAuth tokens are Fernet-encrypted with a key that
lives outside the database, and session tokens are stored as one-way hashes.
The attacker would need the Fernet key (from the environment, not the DB) to
decrypt tokens, or the raw refresh token (from the user's cookie, not the
DB) to forge a session. The database leak alone doesn't grant Gmail/Outlook
access or InboxOS session access.

## Further reading

- [cryptography.io — Fernet](https://cryptography.io/en/latest/fernet/)
- [OWASP — Session Management Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/Session_Management_Cheat_Sheet.html)
