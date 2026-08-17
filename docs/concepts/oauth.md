# OAuth 2.0

## In simple words

OAuth is a way to let InboxOS use your Gmail or Outlook account without ever
seeing your password. You approve a specific set of permissions ("scopes") on
Google's or Microsoft's own login page, and they hand InboxOS a token instead
of your credentials.

## Why InboxOS uses it

InboxOS needs to read and modify mail in Gmail and Outlook. The only
supported, secure way to do that on modern accounts is OAuth 2.0 — both
providers require it for API access (IMAP/password-based auth is being phased
out and offers no scoped permissions).

## How it works here

*Verified in code (`backend/app/auth/service.py`, `backend/app/auth/outlook_service.py`).*

1. `GET /api/v1/auth/google` (or `/api/v1/auth/outlook`) builds a provider
   consent URL with `client_id`, `redirect_uri`, `scope`, PKCE parameters, and
   a CSRF `state` value, then redirects the browser to Google/Microsoft.
2. The user approves the requested scopes on the provider's own page —
   InboxOS never sees the password.
3. The provider redirects back to InboxOS's callback route with a short-lived
   `code`.
4. InboxOS exchanges that code (plus the PKCE `code_verifier`) for an
   **access token** and a **refresh token**.
5. Both tokens are encrypted with Fernet and stored in PostgreSQL — see
   [Email Security](email-security.md).

Gmail scopes actually requested: `openid`, `userinfo.email`,
`userinfo.profile`, `gmail.modify`. `gmail.modify` allows read, label, move,
archive, and trash — it does **not** allow permanent delete (that needs
`https://mail.google.com/`, which InboxOS does not request).

## Example

A user clicks "Connect Gmail." They see Google's real consent screen listing
"Read, compose, and send emails from your Gmail account." They click Allow.
Google redirects back with a code; InboxOS exchanges it server-side and the
user lands on `/dashboard`, already connected — no password ever touched
InboxOS's servers.

## Interview question

**Why is OAuth better than just asking the user for their Gmail password?**

## Short answer

A password grants full account access forever and can't be scoped or
revoked selectively. OAuth grants a specific, revocable set of permissions
(`gmail.modify`, not full account control), and the user can revoke InboxOS's
access at any time from their Google/Microsoft account settings without
changing their password.

## Further reading

- [Google — OAuth 2.0 for Web Server Applications](https://developers.google.com/identity/protocols/oauth2/web-server)
- [Microsoft identity platform — OAuth 2.0 authorization code flow](https://learn.microsoft.com/en-us/entra/identity-platform/v2-oauth2-auth-code-flow)
- [RFC 6749 — The OAuth 2.0 Authorization Framework](https://datatracker.ietf.org/doc/html/rfc6749)
