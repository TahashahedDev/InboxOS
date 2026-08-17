# JWT and Cookies

## In simple words

Once a user is authenticated, InboxOS needs a way to remember "this browser
belongs to this user" on every request without asking them to log in again.
A JWT is a small, signed, tamper-proof token that encodes the user's ID and
an expiry time. It gets stored in a cookie the browser sends automatically.

## Why InboxOS uses it

InboxOS is a stateless FastAPI backend: it doesn't want to keep a
server-side session store for every logged-in user (that adds a dependency
and a scaling bottleneck). A signed JWT lets the server verify "this token is
valid and unmodified" using only a secret key it already has — no database
lookup needed for the access token itself.

## How it works here

*Verified in code (`backend/app/core/security.py`, `backend/app/auth/router.py`).*

- **Access token** (`inboxos_token`): a JWT signed with HS256, containing
  `sub` (user ID) and `exp`. Default lifetime: 15 minutes
  (`JWT_ACCESS_TOKEN_EXPIRE_MINUTES`).
- **Refresh token** (`inboxos_refresh`): a random 32-byte value, *not* a JWT.
  The raw value goes to the client cookie; only its SHA-256 hash is stored in
  the `session_tokens` table. Default lifetime: 7 days.
- Both cookies are set with `httponly=True`, `samesite="lax"`, and
  `secure=True` in production (`APP_ENV == "production"`).
- When the access token expires, the frontend calls
  `POST /api/v1/auth/refresh`. The backend looks up the refresh token's hash,
  **revokes it, and issues a brand-new access + refresh pair** — this is
  refresh token rotation, confirmed in `AuthService.refresh_session`.
- Every other API request is authenticated by decoding the `inboxos_token`
  cookie — no database round-trip required unless the token has expired.

## Example

A user's access token expires while they're reading email. Their next API
call gets a 401 with `TOKEN_EXPIRED`. The frontend transparently calls
`/auth/refresh`, receives new cookies, and retries — the user never notices.

## Interview question

**Why store the JWT in an HttpOnly cookie instead of `localStorage`?**

## Short answer

`localStorage` is readable by any JavaScript running on the page, so a single
XSS vulnerability anywhere in the app can steal the token. An HttpOnly cookie
is invisible to JavaScript entirely — the browser attaches it to requests
automatically, but `document.cookie` never exposes it, which removes an
entire class of token-theft attacks.

## Further reading

- [RFC 7519 — JSON Web Token (JWT)](https://datatracker.ietf.org/doc/html/rfc7519)
- [MDN — HTTP cookies (HttpOnly, SameSite, Secure)](https://developer.mozilla.org/en-US/docs/Web/HTTP/Cookies)
