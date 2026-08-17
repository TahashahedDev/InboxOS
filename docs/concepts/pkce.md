# PKCE (Proof Key for Code Exchange)

## In simple words

PKCE stops someone from stealing the temporary "authorization code" mid-flight
and using it to log in as the user. It's a proof that the app finishing the
OAuth flow is the same app that started it.

## Why InboxOS uses it

The OAuth authorization code travels through a browser redirect — a URL that
can, in theory, be logged, cached, or intercepted. Without PKCE, anyone who
grabs that code could exchange it for tokens themselves. PKCE closes that gap
even though InboxOS's OAuth callback is a confidential backend (not a public
SPA), because it costs nothing and follows current OAuth best practice
(RFC 8252 recommends PKCE for all clients, not just public ones).

## How it works here

*Verified in code (`backend/app/core/security.py`).*

1. Before redirecting to Google/Microsoft, InboxOS generates a random
   `code_verifier` (64 bytes via `secrets.token_urlsafe(64)`).
2. It hashes the verifier: `code_challenge = BASE64URL(SHA256(code_verifier))`.
3. Only the `code_challenge` is sent in the authorization URL. The raw
   verifier never leaves the server — it's packed into a signed, HttpOnly
   `oauth_state` cookie instead.
4. On callback, InboxOS sends the original `code_verifier` alongside the
   authorization code when exchanging for tokens.
5. Google/Microsoft recomputes the hash and rejects the exchange if it
   doesn't match the `code_challenge` from step 2.

This uses the `S256` method (SHA-256), the stronger of the two PKCE methods
defined in RFC 7636.

## Example

An attacker who sniffs the redirect URL sees the authorization `code` and the
`code_challenge` — but not the `code_verifier`, which never appeared in any
URL. Even with the code, the attacker's token exchange attempt fails because
they can't supply the matching verifier.

## Interview question

**What attack does PKCE actually prevent, concretely?**

## Short answer

Authorization code interception. If an attacker captures the redirect
(browser history, a proxy log, a malicious app registering the same custom
URI scheme), they still can't turn that code into an access token because the
token exchange requires the original `code_verifier`, which was never
transmitted anywhere except inside a signed, HttpOnly cookie.

## Further reading

- [RFC 7636 — Proof Key for Code Exchange](https://datatracker.ietf.org/doc/html/rfc7636)
- [Google — PKCE support for OAuth 2.0](https://developers.google.com/identity/protocols/oauth2/native-app)
