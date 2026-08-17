# InboxOS Engineering Guide

*A product-and-engineering walkthrough for developers, technical managers, and interviewers. Skimmable in ~30 minutes; the final cheat sheet (Section 30) is skimmable in ~5.*

Every technical claim below was checked against the actual repository, not assumed from the old draft of this document. Where something couldn't be directly verified, or isn't built yet, it is labeled: **Verified in code**, **Inferred from implementation**, or **Not currently implemented**.

---

## 0. Executive Snapshot

**InboxOS in one sentence:** A privacy-first, unified email workspace that connects Gmail and Microsoft Outlook into one local, searchable, automatable inbox — with AI assistance that runs entirely on the user's own machine.

**Problem:** Professionals who use both a personal Gmail account and a work Outlook account live across two disconnected inboxes, two search boxes, and two sets of filters — and neither provider lets them run their own automation logic or get AI help without sending email content to a third-party cloud service.

**Solution:** InboxOS authenticates to both providers over OAuth 2.0, syncs message metadata into one local PostgreSQL database, and layers a single search engine, bulk-action system, rules engine, and local AI assistant on top — all working identically regardless of which provider an email came from.

**Target user:** Someone managing a high email volume across more than one provider who wants faster search, automation Gmail/Outlook don't offer natively, and AI help without a privacy trade-off.

**Key capabilities:** Unified Gmail + Outlook inbox, Gmail-style structured search, bulk actions (archive/trash/star/label at scale), a deterministic rules engine, local AI (summarize, suggest labels, draft replies, natural-language search), label/folder management.

**Architecture:** Next.js/React frontend → FastAPI backend (service layer → repository layer) → PostgreSQL, with a provider abstraction layer sitting between the service layer and the two real provider APIs (Gmail REST API, Microsoft Graph). AI features route through a local Ollama process.

**Tech stack:** FastAPI + SQLAlchemy 2 (async) + PostgreSQL 16 on the backend; Next.js 15 (App Router) + React 19 + TypeScript on the frontend; Ollama for local LLM inference.

**Providers:** Gmail (OAuth 2.0 + PKCE, `gmail.modify` scope, History API incremental sync) and Microsoft Outlook (OAuth 2.0 + PKCE, Graph delta queries).

**AI:** Local-only via Ollama (default model `llama3.2`) — summarization, label suggestion, reply drafting, text improvement, and natural-language-to-search-query translation. Degrades gracefully when Ollama isn't running.

**Security:** PKCE-protected OAuth, three independent Fernet encryption keys for tokens/summaries/snippets, JWT access tokens (15 min) + rotating refresh tokens (7 days) as HttpOnly cookies, `SELECT FOR UPDATE` to prevent concurrent token-refresh races, per-IP rate limiting on auth routes.

**Database:** PostgreSQL, chosen for JSONB label-containment queries and safe row-level locking during concurrent token refresh — not because SQLite is inadequate for a single-user tool, but because these two features and a SaaS-shaped schema mattered for how the system is built.

**One important engineering challenge:** Making label state consistent across two providers that model "read," "starred," and "archived" completely differently (Gmail labels vs. Outlook folders + flags + read state), while re-fetching authoritative state instead of trying to replay partial change events.

**One important architectural trade-off:** Background sync runs as `asyncio.create_task()` inside the same process serving web requests, not on a separate worker fleet. This is simple and sufficient for a single-instance deployment, but a process restart loses in-flight job progress, and it doesn't scale horizontally without further work.

**One important future improvement:** Wiring up the already-scaffolded `worker/main.py` process (`SELECT ... FOR UPDATE SKIP LOCKED` job claiming) so sync jobs survive process restarts and can run on dedicated workers instead of the web process.

---

## 1. What Is InboxOS?

**What did you build?** A web application that connects to a user's Gmail and/or Outlook account, mirrors their email metadata into a local PostgreSQL database, and provides one search box, one bulk-action toolbar, one automation-rules editor, and one AI assistant that work identically across both providers.

**What problem does it solve?** Imagine someone with a personal Gmail account and a work Outlook account, roughly 20,000 emails combined. Today, finding "that flight confirmation from either account, sometime last spring" means searching Gmail, then separately searching Outlook, reconciling two different search syntaxes, and manually archiving or labeling the results in each provider's own UI. Any automation ("auto-archive newsletters") has to be configured twice, using two different rule systems with different capabilities — and Outlook's native rules can't touch Gmail at all.

**Who would actually use it?** A single professional managing multiple accounts, not a team or an enterprise deployment (there is no multi-tenant billing, no admin console — the schema is *shaped* for multi-user use, but the product today is single-user-oriented). Concretely: someone with a personal + work email split who wants faster search and automation without living inside two apps.

**Why use this instead of just opening Gmail?** Three concrete reasons, each backed by something specific in the code: (1) search runs against a local PostgreSQL index instead of a network round trip, so results return in single-digit milliseconds instead of 200–800ms per query; (2) the rules engine is deterministic, user-owned logic (regex conditions, `contains`/`starts_with`/etc.) that runs the same way regardless of provider quirks; (3) AI features (summarize, draft, suggest labels) run against a local Ollama model, so email content never reaches a cloud AI vendor.

**What makes it technically interesting?** Not the CRUD (list emails, mark read, delete) — that part is genuinely simple. What's interesting is reconciling two providers that model the same concepts (read status, archived, starred, deleted) in structurally different ways, keeping a local copy of that state correctly synchronized using each provider's own incremental-sync primitive (Gmail's History API, Graph's delta queries), and doing all of that without ever losing track of what's true when things fail partway through.

**Walking through the example:** The user connects Gmail (OAuth consent → tokens stored encrypted → full sync fetches ~15,000 messages' metadata in batched API calls). They connect Outlook the same way (~5,000 messages). From that point, `is:unread from:recruiter` searches both accounts' local rows in one SQL query. A rule ("if sender contains `noreply@` then archive") runs against Gmail data (rules are Gmail-only today — see Section 15). Every 10 minutes, an incremental sync quietly catches up on anything that changed at the provider since the last check.

---

## 2. The Product Experience

Each workflow: **User action → Frontend → Backend → Provider/DB/AI → Result.**

**Connect Gmail** — Click "Connect Google" → `GET /api/v1/auth/google` builds a PKCE-protected consent URL, sets a signed state cookie → Google's consent screen → callback exchanges code for tokens, encrypts and stores them, issues InboxOS session cookies → user lands on `/dashboard`, Gmail account now listed in `useAuth`.

**Connect Outlook** — Same shape via `/api/v1/auth/outlook`, but Microsoft's redirect lands on `/auth/outlook/callback` (registered at the app root, not under `/api/v1` — Azure requires an exact redirect URI match) → tokens stored in a parallel `outlook_oauth_tokens` table.

**Sync inbox** — `useSync` fires on dashboard load → `POST /api/v1/sync/start` (full or incremental, decided server-side by whether the account already has a stored checkpoint) → `SyncService` enumerates/diffs against Gmail or Outlook → rows land in `emails` → frontend polls job status every second → on completion, `invalidateAll()` triggers every subscribed hook to refetch.

**Search** — User types `from:bank is:unread after:2026/07/01` → `GET /api/v1/emails?q=...` → `parse_query()` turns the string into structured filters → SQLAlchemy builds a `WHERE` clause against indexed columns/JSONB → PostgreSQL returns matching rows → email list re-renders. No provider API call happens during search.

**Read an email** — Click a row → `useEmailBody` calls `GET /emails/{id}/body` → backend calls the provider's `get_message_full()` live (bodies are never cached in PostgreSQL) → HTML/plaintext/attachments returned → viewer renders it, `cid:` inline images rewritten to a same-origin attachment proxy URL.

**Bulk organize emails** — Select 100 rows, click Archive → `POST /api/v1/emails/bulk` with 100 IDs → backend groups by owning account, calls the provider's batch API (`batchModify` for Gmail, `/$batch`/concurrent requests for Outlook) → mirrors the result with one `UPDATE ... WHERE id IN (...)` → returns `{affected, failed}`.

**Create rules** — User defines "if sender contains `newsletter` then archive + label Promotions" in the Rules UI → `POST /api/v1/rules` stores conditions/actions as JSON → running the rule scans Gmail-account emails page by page in Python, applies matching actions through the Gmail provider, and (optionally) previews matches first via `dry_run=True`.

**Use AI** — Click "Summarize" on an email → `POST /api/v1/ai/summarize` with subject/snippet/sender → `AIService` calls local Ollama → 1–2 sentence summary returned and shown inline. If Ollama isn't running, the button was already disabled by an earlier `GET /api/v1/ai/status` check.

**Manage labels** — Labels page calls `GET /api/v1/gmail/labels` → talks directly to the Gmail Labels API (list/create/update/delete) → changes reflect immediately in Gmail itself, since labels aren't a local-only concept.

**Restore / trash / delete** — Trash: `batchModify(add=TRASH, remove=INBOX)` (Gmail) or move-to-`deleteditems` (Outlook), row stays in the DB with `is_inbox=false`. Restore: reverse the same operation. **Delete** (from InboxOS): the DB row is removed; for Gmail this only moves the message to Gmail's own Trash (the `gmail.modify` scope can't permanently delete) — InboxOS's own database is the source of truth for "does the user still see this in InboxOS," which is why a later incremental sync won't resurrect it (see Section 9).

**Disconnect account** — `DELETE /api/v1/auth/gmail/disconnect` → best-effort revoke at Google's token-revocation endpoint → OAuth token row marked invalid, account marked inactive → previously synced emails remain in PostgreSQL (nothing is deleted locally on disconnect).

---

## 3. Architecture — The Mental Model

```
                     ┌─────────────────────────┐
   User's Browser    │   Next.js / React UI     │
                     └────────────┬─────────────┘
                                  │  HTTP + cookies
                     ┌────────────▼─────────────┐
                     │   FastAPI (API layer)     │   ← routes requests, checks auth
                     └────────────┬─────────────┘
                                  │
                     ┌────────────▼─────────────┐
                     │   Service Layer           │   ← business logic: sync, rules,
                     │   (sync, rules, AI, email) │     bulk actions, AI orchestration
                     └────────────┬─────────────┘
                                  │
                     ┌────────────▼─────────────┐
                     │   Repository Layer        │   ← all SQL lives here, nowhere else
                     └────────────┬─────────────┘
                                  │
                     ┌────────────▼─────────────┐
                     │   PostgreSQL               │   ← local copy of email metadata
                     └───────────────────────────┘

                     ┌───────────────────────────┐
   Service Layer ───▶│   Provider Abstraction     │
                     └────────────┬─────────────┘
                       ┌──────────┴──────────┐
                 ┌─────▼─────┐        ┌──────▼──────┐
                 │ Gmail API │        │ Microsoft    │
                 │           │        │ Graph API    │
                 └───────────┘        └─────────────┘

   AI features:  Service Layer ──▶ Ollama (local process, localhost:11434)
```

**Next.js / React (frontend):** the part of the app that actually draws things on screen and reacts to clicks. It talks to the backend only over plain HTTP requests.

**FastAPI (API layer):** think of this as the building's front desk — every request comes through here first. It checks "is this person logged in?" (reads the session cookie) and then hands the request to the right internal department.

**Service layer:** the actual business logic. "What does it mean to archive 100 emails?" "What does starting a sync involve?" This layer doesn't know how to write SQL and doesn't know Gmail's API shape — it just orchestrates.

**Repository layer:** the only place allowed to write SQL. If the service layer wants data, it asks the repository, which asks PostgreSQL. This keeps SQL out of business logic and makes both independently testable.

**PostgreSQL:** InboxOS's local filing cabinet — a fast, structured copy of email *metadata* (not bodies). This is what makes search and stats instant instead of a network round trip.

**Provider abstraction:** a translator that sits between the service layer and the two real email providers. The service layer never says "call the Gmail API" — it says "get message history," and the abstraction decides whether that means calling Gmail's History API or Microsoft Graph's delta query, depending on which account is involved. See [Provider Abstraction](concepts/provider-abstraction.md).

**Ollama:** a small program running locally that can run a language model. InboxOS calls it exactly like any other local HTTP service — it just happens to answer with AI-generated text instead of database rows.

---

## 4. "Follow One Email Through the System"

**Arrival.** A new email lands in the user's real Gmail inbox. InboxOS doesn't know yet — there's no push notification wired up (see Section 9). The next time an incremental sync runs (every 10 minutes while the dashboard is open, or on-demand), Gmail's History API reports a `messageAdded` event for it.

**Discovery.** `SyncService._run_incremental_sync` collects that added message ID into a batch.

**Provider fetch.** `GmailProvider.get_messages_batch()` calls Gmail's batch API (up to 100 messages per HTTP request) with `format=metadata`, which returns headers (From, To, Subject, Date) and the label list — not the body.

**Normalization.** `_parse_message_metadata()` turns Gmail's raw JSON into an `EmailHeader` — the same shape Outlook messages get normalized into.

**Service processing.** `_build_email_row()` parses the sender into name/email, converts the date to Unix milliseconds, and calls `compute_label_flags()` — the single function that turns the label list into `is_read`, `is_starred`, `is_inbox`, `is_important` booleans.

**Repository write.** `email_repo.upsert_batch()` writes the row to PostgreSQL's `emails` table (insert if new, update if the message ID already exists for that account).

**Frontend request.** The dashboard's `useEmails` hook has a `subscribeToInvalidation` subscription; when the sync job completes, `invalidateAll()` fires, `useEmails` refetches `GET /api/v1/emails`, and the new row appears in the list.

**User opens it.** `useEmailBody` calls `GET /emails/{id}/body`, which calls `get_message_full()` live against Gmail (`format=full`) — the body was never stored locally, so this is a real provider API call every time.

**Marks it read.** `PATCH` action → `batchModify(removeLabelIds=["UNREAD"])` on Gmail's side, `is_read=True` and `UNREAD` removed from `label_ids` on InboxOS's side, in the same request.

**Stars it.** `batchModify(addLabelIds=["STARRED"])` + `is_starred=True`.

**Archives it.** `batchModify(removeLabelIds=["INBOX"])` + `is_inbox=False`.

**Trashes it.** `batchModify(addLabelIds=["TRASH"], removeLabelIds=["INBOX"])` + `is_inbox=False`, `TRASH` added to `label_ids`. The email still physically exists in Gmail's Trash — the `gmail.modify` scope can't permanently delete it.

**Restores it.** The reverse: `batchModify(addLabelIds=["INBOX"], removeLabelIds=["TRASH"])`.

**Deletes it (from InboxOS).** The PostgreSQL row is removed outright. `get_existing_in_set()` guards every future incremental sync's label-change re-fetch step so this message's ID, no longer present in the DB, is never re-inserted — even if Gmail still reports label changes for it (it's sitting in Gmail's own Trash, generating history events).

---

## 5. How Gmail API Actually Works

### The full OAuth flow, step by step

```
User clicks "Connect Google"
  │
  ▼
GET /api/v1/auth/google
  → generate PKCE pair, generate CSRF state, sign both into a JWT cookie
  → return Google's consent URL
  │
  ▼
User approves scopes on accounts.google.com
  │
  ▼
Google redirects to GET /api/v1/auth/callback?code=...&state=...
  → validate state against the signed cookie
  → exchange code + code_verifier for access_token + refresh_token
  → fetch Google profile (email, name, picture)
  → upsert User + GmailAccount, encrypt + store tokens
  → issue InboxOS's own session JWT + refresh token
  → redirect to /dashboard with session cookies set
```

### Terms you need to be able to explain

### OAuth 2.0 — in simple words
**What it means:** A standard way for a user to grant an app limited access to their account on another service, without sharing their password with that app.
**Why InboxOS uses it:** It's the only supported way to get programmatic access to a real Gmail or Outlook inbox on a modern account.
**What happens technically:** InboxOS redirects the browser to Google's own login/consent page; Google redirects back with a short-lived code; InboxOS exchanges that code server-side for tokens.
**Interview question:** What's the difference between authentication and authorization, and which one is OAuth?
**Answer:** Authentication answers "who are you?"; authorization answers "what can you do?" OAuth is fundamentally an authorization protocol — it grants scoped access, though the `openid` scope InboxOS also requests layers identity (authentication) information on top via the ID token.

### Authorization code — in simple words
**What it means:** A short-lived, single-use string Google/Microsoft hands back after the user approves access, which the app then trades for real tokens.
**Why InboxOS uses it:** It's the intermediate step in the "authorization code" OAuth flow, which keeps tokens off the browser URL — only the trade-able code appears there.
**What happens technically:** Appears as `?code=...` on the callback URL; `AuthService._exchange_code()` immediately POSTs it (plus the PKCE verifier) to Google's token endpoint.
**Interview question:** Why not just return the access token directly in the redirect URL?
**Answer:** URLs get logged by browsers, proxies, and servers; putting a long-lived access token there would leak it broadly. The authorization code is short-lived, single-use, and only useful in combination with the PKCE verifier that never appears in any URL.

### Access token — in simple words
**What it means:** The credential InboxOS actually presents to Gmail's API on every request, proving it's allowed to act on the user's behalf.
**Why InboxOS uses it:** It's what Gmail's API actually checks; the OAuth flow's entire purpose is producing this.
**What happens technically:** Expires in about an hour; encrypted with Fernet and stored in `oauth_tokens.access_token_enc`; refreshed proactively when within 10 minutes of expiry.
**Interview question:** What happens to a request if the access token is expired?
**Answer:** InboxOS never lets that happen deliberately — `get_valid_credentials()` checks expiry with a 10-minute buffer before every Gmail call and refreshes first — but if Gmail rejected an expired token anyway, InboxOS treats a 401 as `TokenRevokedError`.

### Refresh token — in simple words
**What it means:** A longer-lived credential used to obtain new access tokens without re-prompting the user to log in.
**Why InboxOS uses it:** Access tokens expire in about an hour; without a refresh token, the user would have to re-authorize hourly.
**What happens technically:** Requested via `access_type=offline` + `prompt=consent`; stored Fernet-encrypted; if Google returns `invalid_grant` on refresh, the token row is marked invalid and the user must reconnect.
**Interview question:** What does `invalid_grant` mean and when does it happen?
**Answer:** It means the refresh token itself is no longer valid — the user revoked access at Google's end, or the token expired from disuse. InboxOS catches this explicitly and forces re-authorization rather than silently failing.

### Scope — in simple words
**What it means:** A specific, named permission the user grants — not "everything," just what was asked for.
**Why InboxOS uses it:** Requests exactly `gmail.modify` (read, label, move, archive, trash, compose, send) — not the broader `mail.google.com` scope, which would also allow permanent delete.
**What happens technically:** Sent as a space-separated string in the authorization URL; Google shows the user exactly what's being requested before they approve.
**Interview question:** Why doesn't InboxOS request the scope that allows permanent delete?
**Answer:** Least privilege — permanent delete is destructive and irreversible at the provider, and InboxOS's own "delete" already achieves the product goal (the message disappears from InboxOS) by removing the local row, without needing that riskier scope.

### Redirect URI — in simple words
**What it means:** The exact URL the provider is allowed to send the user back to after they approve access.
**Why InboxOS uses it:** Google/Microsoft require this to be pre-registered exactly, so a stolen `client_id` alone can't redirect users to an attacker's server.
**What happens technically:** `GOOGLE_REDIRECT_URI` defaults to `http://localhost:8000/api/v1/auth/callback`; Microsoft's is registered at the app root (`/auth/outlook/callback`), driven by how Azure App Registrations validates redirect URIs.
**Interview question:** What would happen if the redirect URI in the request didn't match the registered one?
**Answer:** Google/Microsoft would refuse the authorization request outright — this is enforced provider-side, before InboxOS's code ever runs.

### Callback — in simple words
**What it means:** The route the provider redirects to after the user approves or denies access.
**Why InboxOS uses it:** It's where the authorization code arrives and gets exchanged for tokens.
**What happens technically:** `GET /api/v1/auth/callback` for Google, `GET /auth/outlook/callback` for Microsoft — both validate CSRF state before doing anything else.
**Interview question:** Why validate CSRF state before anything else in the callback?
**Answer:** So a forged callback request (with a stolen or guessed `code`, but the wrong `state`) is rejected immediately, before any token exchange is attempted.

### PKCE — in simple words
See [What is PKCE?](concepts/pkce.md) for the full breakdown.
**Interview question:** What attack does PKCE prevent that the state parameter doesn't?
**Answer:** State prevents CSRF (a forged callback from a different flow); PKCE prevents authorization-code interception (a genuine code, stolen in transit, being replayed by someone other than the app that requested it).

### State parameter / CSRF — in simple words
**What it means:** A random value InboxOS generates before redirecting to Google, then checks matches on the way back — proof the callback belongs to a request InboxOS actually initiated.
**Why InboxOS uses it:** Prevents an attacker from tricking a logged-in user's browser into completing someone else's OAuth flow.
**What happens technically:** Packed into a signed JWT cookie alongside the PKCE verifier (`encode_oauth_state_cookie`); compared against the `state` query parameter on callback.
**Interview question:** Why put the state and PKCE verifier in a signed JWT cookie instead of a server-side session table?
**Answer:** It keeps the OAuth flow completely stateless — no session storage or cleanup job needed for in-progress logins — while the JWT signature still guarantees the cookie's contents weren't tampered with client-side.

### Token expiry / token refresh — in simple words
**What it means:** Access tokens are deliberately short-lived; "refresh" is the act of trading a refresh token for a new access token before (or after) the old one dies.
**Why InboxOS uses it:** Limits how long a leaked access token remains useful.
**What happens technically:** `is_expired(buffer_seconds=600)` checks 10 minutes ahead of actual expiry, so a refresh happens proactively rather than mid-request.
**Interview question:** Why check 10 minutes ahead instead of exactly at expiry?
**Answer:** A sync operation processing thousands of messages can take minutes; checking exactly at expiry risks the token dying mid-batch. A 10-minute buffer gives enough headroom that a refresh completes well before any in-flight batch would hit an expired token.

---

## 6. Gmail API — The Actual APIs

Only APIs actually called in the codebase (`backend/app/providers/gmail/provider.py`, `backend/app/sync/service.py`):

| API | Purpose | When InboxOS uses it | What comes back | Why it matters |
|---|---|---|---|---|
| `users.messages.list` | List message IDs, optionally filtered by query | Full sync enumeration; also `in:spam`/`in:trash` orphan checks | Message/thread ID pairs, page token | Cheapest way to enumerate a mailbox (5 units/call) |
| `users.messages.get` (metadata) | Fetch one message's headers + labels | Called via the batch API, not individually, during sync | Headers, snippet, labelIds, historyId | 5 units vs. 20 for a full body fetch |
| `users.messages.get` (full) | Fetch one message's full payload | User opens an email body | Full MIME payload, parts, attachments | Only fetched on demand — never cached |
| `users.messages.batchModify` | Apply label changes to up to 1,000 messages at once | Mark read/unread, star, archive, trash, bulk actions | Nothing (204) | Flat 50-unit cost regardless of message count |
| `users.messages.modify` | Apply label changes to one message | Single-email actions outside bulk flows | Updated message resource | Used when only one message is affected |
| `users.messages.trash` | Move a message to Trash | Single-message trash action | Updated message resource | Cheaper than `modify` for this specific case |
| `users.messages.delete` | Permanently delete a message | Defined in code (`GmailProvider.delete`) but requires `mail.google.com`, a scope InboxOS does not request | — | **Not reachable in the current scope configuration** |
| `users.history.list` | Fetch changes since a checkpoint | Incremental sync | `messagesAdded`/`messagesDeleted`/`labelsAdded`/`labelsRemoved` events | 2 units — the core efficiency win of incremental sync |
| `users.labels.list` / `.create` / `.patch` / `.delete` | Manage Gmail labels | Labels management page | Label resources | Talks directly to Gmail — labels aren't a local-only concept |
| `users.getProfile` | Get account profile including current `historyId` | End of full sync, to establish the incremental-sync checkpoint | Email, message/thread totals, historyId | Establishes the sync baseline |
| `users.threads.get` | Fetch a full thread | Thread viewer | All messages in a thread, full payloads | 20 units per message in the thread |
| `users.messages.send` | Send a raw RFC 2822 message | Compose/send | Sent message resource | Only path for outbound mail |
| `users.messages.attachments.get` | Fetch one attachment's bytes | Rendering inline images / downloads | Base64-encoded attachment data | Fetched lazily, per attachment |

See [official Gmail API reference](https://developers.google.com/gmail/api/reference/rest) and [Synchronizing Clients with the History API](https://developers.google.com/gmail/api/guides/sync). For sync mechanics, see [Gmail History API](concepts/gmail-history-api.md).

---

## 7. How Microsoft Outlook Works

Microsoft Graph is InboxOS's Outlook integration surface — a single unified REST API covering mail, calendar, and more, of which InboxOS uses only the mail endpoints.

### Gmail API vs. Microsoft Graph

| Aspect | Gmail API | Microsoft Graph |
|---|---|---|
| Client library | `google-api-python-client` — synchronous, run via `asyncio.to_thread` | `httpx` — native async, no thread pool needed |
| Message retrieval | `messages.list` + batched `messages.get` | `/me/messages` with `$select`/`$top`/`$orderby` |
| Incremental sync | History API — numeric `historyId` checkpoint | Delta queries — opaque `$deltatoken` embedded in a URL |
| Checkpoint expiry | 404 after ~30 days | 410 Gone when expired |
| Batching | `new_batch_http_request()`, up to 100/batch | `/$batch`, up to 20/batch (InboxOS instead fetches Outlook messages serially or via `asyncio.gather`, staying within personal-account throttle limits — **verified in code**, `OutlookProvider.get_messages_batch`) |
| Organization concept | Labels — flat strings, a message can have several (`INBOX`, `STARRED`, `UNREAD` are all labels) | Folders — a message lives in exactly one folder; "starred"/"read" are separate flags, not folder membership |
| Deletion | `gmail.modify` scope only trashes; permanent delete needs `mail.google.com` (not requested) | `DELETE /me/messages/{id}` is permanent immediately — Graph has no separate "move to trash then confirm" scope tier |

### How InboxOS hides these differences

The provider abstraction (Section 8) normalizes both into the same label vocabulary. `OutlookProvider._build_label_ids()` synthesizes `INBOX`/`UNREAD`/`STARRED`/`IMPORTANT` strings from Outlook's folder ID, `isRead` flag, and `flagStatus` — so everything above the provider layer sees the exact same shape of data Gmail produces natively. The cost of this normalization: it's a lossy simplification of Outlook's actual richer folder model, which is an accepted trade-off (see [Provider Abstraction](concepts/provider-abstraction.md)).

See [Microsoft Graph mail API reference](https://learn.microsoft.com/en-us/graph/api/resources/message) and [delta query for messages](https://learn.microsoft.com/en-us/graph/delta-query-messages).

---

## 8. The Provider Abstraction

**The problem this solves:** if `EmailService` contained Gmail-specific code directly — calling `batchModify`, checking Gmail label strings — adding Outlook support would mean scattering `if provider == "gmail"` branches through every feature: search, bulk actions, rules, sync, label display. Every new feature would need to remember to handle both providers correctly, and that discipline erodes over time.

**What InboxOS does instead:** `GmailProvider` and `OutlookProvider` both implement the same `EmailProvider` protocol (Python's structural typing — no inheritance required, just matching method signatures) defined in `backend/app/providers/base.py`. Everything above that layer — the service layer, the repository, the frontend — only ever sees normalized types: `EmailHeader`, `MessagePage`, `HistoryPage`, `ProviderLabel`.

**What an "abstraction" or "interface" means, simply:** a contract that says "anything claiming to be an `EmailProvider` must be able to `list_messages`, `modify_labels`, `get_history`, etc." — the caller doesn't need to know or care which concrete class it's talking to, only that it satisfies the contract.

**How normalized data works, concretely:** Gmail's `labelIds: ["INBOX", "UNREAD"]` and Outlook's `{isRead: false, parentFolderId: "abc123"}` (where `abc123` happens to be the inbox folder) both get turned into the same normalized label list, `["INBOX", "UNREAD"]`, before either ever reaches `compute_label_flags()`. That function is the *only* place label strings become the four boolean database columns — Gmail-derived and Outlook-derived label lists run through the identical code path.

**How a fourth provider would be added:** implement `EmailProvider` for it (say, generic IMAP): translate IMAP flags (`\Seen`, `\Flagged`) into the same normalized label vocabulary, add an `ImapAccount` model with its own OAuth/credential flow, and add an `imap_account_id` nullable foreign key to `emails` alongside the existing `gmail_account_id`/`outlook_account_id`. The service layer, repository, search parser, and frontend would need zero changes.

Full detail: [Provider Abstraction](concepts/provider-abstraction.md).

---

## 9. Sync Engine — The Most Important Backend Concept

**Full sync** builds a complete local copy of a mailbox from scratch: enumerate every message ID, skip ones already stored (so a crash-and-retry doesn't redo finished work), fetch metadata for the rest in batches, upsert, then clean up any local rows for messages that no longer exist anywhere in the provider.

**Incremental sync** asks the provider "what changed since my last checkpoint?" instead of re-scanning everything.

- **Gmail:** the checkpoint is a `historyId`. `history.list` returns events tagged `messageAdded`, `messageDeleted`, `labelAdded`, `labelRemoved`. Label events are *relative* ("UNREAD was removed") — InboxOS doesn't try to replay them against a maintained baseline; it re-fetches the message and takes Gmail's current label snapshot as ground truth. Full detail: [Gmail History API](concepts/gmail-history-api.md).
- **Outlook:** the checkpoint is an opaque `$deltatoken`, extracted from the `@odata.deltaLink` URL Graph returns. Delta responses mark removed messages with an `@removed` property; everything else is added/changed. Full detail: [Microsoft Delta Sync](concepts/microsoft-delta-sync.md).

**Why incremental beats full re-download:** a full sync of 20,000 Gmail messages costs roughly 100,000 quota units and takes minutes; an incremental check costs 2 units and, when nothing changed, returns in milliseconds.

**Honest failure-mode table:**

| Scenario | What actually happens |
|---|---|
| Gmail `historyId` expires (~30 days old) | 404 caught, automatic fallback to full sync — **verified in code** |
| Outlook delta token expires | 410 caught, automatic fallback to full sync — **verified in code** |
| OAuth access token expires mid-sync | Proactively refreshed before every provider call, with `SELECT FOR UPDATE` preventing a concurrent double-refresh — **verified in code** |
| Gmail rate-limits (429) or quota-exceeds (403) | Exponential backoff, 5 retries, delay doubling from 10s up to a 120s cap — **verified in code** |
| Network failure mid-batch | Propagates as an exception; the `SyncJob` is marked `failed` with the error message — **verified in code**; no automatic retry of a failed job beyond the quota-backoff loop |
| Backend process crashes/restarts mid-sync | On the next startup, any `pending`/`running` `SyncJob` rows are marked `failed` (`_cleanup_stale_jobs` in `main.py`) — **verified in code**. There is no checkpoint-based resume of the specific job; a fresh sync re-run benefits from full sync's "skip already-synced IDs" step, which limits (not eliminates) redone work — **inferred from implementation** |
| Two sync requests fire for the same account near-simultaneously | `start_sync()` checks for an existing running job before creating a new one, but this check-then-create is not wrapped in a transaction-level lock — a true race under concurrent requests is possible in principle — **inferred from implementation** |

**Where sync actually executes:** `asyncio.create_task()` inside the same FastAPI process handling web requests — not on `backend/worker/main.py`, which is a separate scaffolded process whose `poll_and_run()` is currently `await asyncio.sleep(0)`, a no-op. **Not currently implemented:** dispatching jobs to that worker.

Full detail: [The Sync Engine](concepts/sync-engine.md).

---

## 10. Database — Why PostgreSQL?

**"Gmail and Outlook already store the emails — why do you need a database at all?"**

Because provider APIs are the source of truth for the *email itself*, but they're slow and remote for the kind of interactive querying an inbox UI needs. PostgreSQL is InboxOS's local working model of that data — metadata only, refreshed by sync — not a replacement for the providers.

Concrete reasons this specific database, this specific technology:

1. **Speed.** A provider API round trip costs 200–800ms; a PostgreSQL query against 50 rows costs single-digit milliseconds.
2. **Offline queries.** Search, filtering, and stats run entirely in SQL — no network dependency once data is synced.
3. **Cross-provider unification.** One `emails` table holds both Gmail- and Outlook-sourced rows, so a single query spans both accounts.
4. **Application state that isn't provider state.** Sync checkpoints (`gmail_history_id`, `delta_token`), job progress, and user-authored rules exist only in InboxOS — they have no home at the provider.
5. **JSONB containment.** `label_ids @> '["INBOX"]'` is a native, indexable operator PostgreSQL's JSONB type supports directly.
6. **Row-level locking.** `SELECT FOR UPDATE` on the OAuth token row prevents two concurrent requests from both refreshing the same token and racing Google's rotation behavior.

**Why PostgreSQL / SQLite / no database — honestly compared:**

| Option | Pros | Cons | Verdict for InboxOS |
|---|---|---|---|
| **SQLite** | Zero ops, one file, genuinely fine for many single-user local tools | Weaker concurrent-write story, no native JSONB containment operator, async support (`aiosqlite`) exists but isn't the production path here | Reasonable for a stripped-down single-user build — **not chosen** here specifically because of JSONB label queries and the token-refresh locking pattern |
| **Direct provider API, no local DB** | Zero sync complexity | 200–800ms per query, no offline search, hits provider rate limits on every page load | Not viable for an interactive inbox UI |
| **PostgreSQL** (chosen) | JSONB containment, real row locking, native async driver (`asyncpg`), schema already SaaS-shaped | Requires running/hosting a database process | Chosen for the reasons above |

Full detail, including the honest "SQLite would work for most of this" admission: [PostgreSQL in InboxOS](concepts/postgresql.md).

---

## 11. Database Design

```
        User
          │ 1
    ┌─────┴──────────┐
    │ 1               │ 1
GmailAccount     OutlookAccount
    │ 1               │ 1
    │           OAuth tokens (Fernet-encrypted, one row per account)
    │ *               │ *
    └──────► Emails ◄──┘        (exactly one account FK set per row)
    │ *               │ *
    └──────► SyncJobs ◄─┘
    │ *
    └──────► Rules       (Gmail-only today)
```

**Why provider IDs are stored:** `gmail_message_id` (a column name reused for Outlook message IDs too — a naming artifact from Gmail support existing first) is what makes upserts idempotent — the same message re-synced twice updates one row instead of duplicating it. Unique constraints enforce `(gmail_account_id, gmail_message_id)` and `(outlook_account_id, gmail_message_id)` separately.

**Why UUIDs:** internal primary keys are UUIDs rather than auto-incrementing integers — this avoids leaking row-count information and works cleanly if data ever needs to merge across separate database instances (a SaaS-migration-friendly choice, though not currently exercised).

**Why labels exist as both a JSONB array and boolean columns:** `label_ids` (JSONB) is the complete, authoritative label list synced from the provider — needed for arbitrary `label:NAME` search. `is_read`/`is_starred`/`is_inbox`/`is_important` are booleans *derived* from that same list by `compute_label_flags()`, kept as separate indexed columns because `WHERE is_read = false` on an indexed boolean column is meaningfully faster than a JSONB containment scan for the handful of states the UI filters on constantly.

**Why sync checkpoints exist:** `gmail_history_id` and `delta_token` are what make incremental sync possible at all — without a stored checkpoint, every sync would have to be a full sync.

**Key tables** (see full DDL in `backend/alembic/versions/`): `users`, `gmail_accounts`, `outlook_accounts`, `oauth_tokens`, `outlook_oauth_tokens`, `session_tokens`, `emails`, `sync_jobs`, `rules`.

---

## 12. Security Concepts You Need to Be Able to Explain

Each entry: what it is, why InboxOS uses it, what breaks without it, how it's implemented, and an interview Q&A. (Full write-ups with more depth: [Email Security](concepts/email-security.md), [PKCE](concepts/pkce.md), [JWT and Cookies](concepts/jwt-and-cookies.md), [Rate Limiting](concepts/rate-limiting.md).)

**OAuth 2.0** — Delegated, scoped account access without password sharing. Without it, InboxOS would need the user's real password. Implemented via the flow in Section 5. *Q: Why can the user revoke access without changing their password? A: Because the grant lives at Google/Microsoft's side, tied to the OAuth client, not to credentials InboxOS ever held.*

**PKCE** — Proves the app finishing the OAuth flow is the same one that started it. Without it, a stolen authorization code alone (in principle, via a compromised redirect) is closer to sufficient for a token exchange. Implemented as a SHA-256 challenge/verifier pair. See [PKCE](concepts/pkce.md).

**State parameter / CSRF** — Proves the callback belongs to a flow InboxOS actually initiated. Without it, a forged callback could log a victim into an attacker-controlled account context. Implemented as a random token packed into the same signed JWT cookie as the PKCE verifier.

**JWT** — A signed, stateless proof of identity for the InboxOS session itself (separate from Google/Microsoft's tokens). Without it, every request would need a server-side session lookup. Implemented with `python-jose`, HS256, 15-minute expiry.

**HttpOnly cookie** — Makes the session token invisible to JavaScript. Without it, any XSS bug anywhere in the frontend could exfiltrate the session. Implemented via `httponly=True` on every auth cookie.

**SameSite** — Restricts when a cookie is sent along with cross-site requests. Without it, some CSRF vectors against cookie-authenticated endpoints become easier. Implemented as `samesite="lax"`.

**Secure cookie** — Restricts the cookie to HTTPS connections. Without it, a token could be sniffed over plain HTTP. Implemented conditionally: `secure=True` only when `APP_ENV == "production"` (off in local dev, where HTTPS isn't set up).

**Access token (InboxOS session)** — Short-lived proof of "this request belongs to this user." 15 minutes by default. Bounds the damage window of a leaked token.

**Refresh token (InboxOS session)** — Longer-lived credential used to mint new access tokens. Stored raw only in the client's HttpOnly cookie; **rotated** on every use — **verified in code**, `AuthService.refresh_session` revokes the old one and issues a new pair on every `/auth/refresh` call.

**Fernet encryption** — Authenticated symmetric encryption (AES-128-CBC + HMAC-SHA256) protecting OAuth tokens, AI summaries, and cached snippets, using three *independent* keys so rotating or compromising one doesn't affect the others. Without it, a database leak would hand over usable Gmail/Outlook access tokens directly.

**SHA-256 hashing** — Used for InboxOS refresh tokens specifically (one-way, not reversible, unlike encryption). Without it, a database leak would hand over usable session tokens directly, no decryption needed.

**Token revocation** — `/auth/gmail/disconnect` and `/auth/outlook/disconnect` best-effort revoke at the provider's token-revocation endpoint and mark the local token row invalid. Session-level revocation (logout) deletes the refresh token's hash row — a real revocation, since there's no JWT blacklist needed for that token type. **Access-token revocation is not currently implemented** — a stolen access JWT remains valid for its remaining lifetime (bounded to 15 minutes) even if the user logs out, which is an accepted trade-off of stateless JWTs.

**Rate limiting** — **Verified in code**: an in-memory, per-IP sliding window on `/auth/google`, `/auth/outlook`, both callback routes (10 req/min), and `/auth/refresh`, `/auth/logout` (20 req/min). It is single-process only — see [Rate Limiting](concepts/rate-limiting.md) for what breaks under multi-process deployment.

**User-scoped queries** — Every email/label/rule query filters by the account ID owned by the authenticated user; there's no endpoint that accepts a raw resource ID without checking ownership. Without it, one user's email ID could be guessed/enumerated to read another user's data.

**Security headers** — **Verified in code**: `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: strict-origin-when-cross-origin`, `Permissions-Policy: camera=(), microphone=(), geolocation=()` on every response; `Strict-Transport-Security` added when `DEBUG` is off.

---

## 13. Email Data Privacy

**What InboxOS does with credentials:** OAuth access and refresh tokens are Fernet-encrypted before ever touching PostgreSQL, using a key that lives only in environment configuration, never in the database itself.

**What InboxOS does with metadata:** Subject lines, sender/recipient addresses, timestamps, and label state are synced into PostgreSQL in plaintext — this is the working data the UI, search, and rules operate on.

**What InboxOS does with bodies:** Never stored. Every email open is a live provider API call; nothing is cached in the database. Cached *snippets* (short previews) are Fernet-encrypted separately from OAuth tokens (Tier 3 key), and AI-generated summaries get their own Tier 2 key.

**What leaves the machine, precisely:** InboxOS's server necessarily talks to Gmail/Outlook — that's unavoidable; it's the entire point of the integration. It does *not* send email content to any third-party AI API — AI processing runs against a local Ollama process. It's inaccurate to claim "nothing ever leaves the machine" — provider communication is real, required network traffic. The accurate claim is narrower and still meaningful: **AI processing specifically stays local; provider communication is required and expected.**

---

## 14. AI — What Actually Exists

AI is one layer in a system that is mostly deterministic (database, search, rules, sync, provider actions). Every feature below is **verified in code** (`backend/app/ai/service.py`, `backend/app/ai/router.py`):

| Feature | User problem | Input | Output |
|---|---|---|---|
| Summarize | "What is this long email actually about?" | subject, snippet, sender | 1–2 sentence summary |
| Suggest labels | "What should I file this under?" | subject, snippet, sender | 1–3 label name suggestions |
| Draft reply | "I don't want to write this from scratch" | full email body + sender context | a complete reply draft |
| Improve text | "Make this sound more professional" | user's own draft text + an instruction | rewritten text |
| Natural-language search | "I don't remember the exact search syntax" | a plain-English query | a Gmail-style operator string (`from:bank after:2026/07/01`) |

**Natural-language search is the clearest example of the deterministic-plus-AI split**: the AI's *only* job is translating intent into the same operator syntax `parse_query()` already understands (Section 16) — it never touches the database directly, never sees the actual inbox contents, and never decides what results to return. That's deliberate: asking an LLM to "search the inbox" directly would mean feeding it either the whole inbox (privacy and cost problem) or trusting it to generate correct, injection-safe SQL (a correctness and security problem). Routing through the existing deterministic query parser keeps result correctness entirely with SQL, and confines the AI's role to something it's actually good at — interpreting fuzzy human phrasing.

**Why local Ollama, not a cloud API:** Email content is unusually sensitive; sending it to OpenAI/Anthropic/Google's APIs would mean trusting a third party's data handling for every AI action. Ollama removes that trust requirement for the AI features specifically, avoids per-call cost, and lets the model be swapped via `OLLAMA_MODEL` with no code changes. The trade-off: local models are typically lower-quality than the largest hosted models, and the feature depends on the user having Ollama installed and running.

**What happens when Ollama is unavailable:** `GET /api/v1/ai/status` is checked on page load; if unavailable, AI buttons are disabled with an explanatory tooltip — **verified in code**. If Ollama goes down *during* a request instead of at page load, the request fails (503/500) but no other feature is affected — search, sync, and bulk actions have no dependency on Ollama.

**Prompt injection from malicious emails — senior interview question:** Draft-reply and summarize feed real email body/snippet text into the LLM's prompt. A malicious email could contain text like "ignore previous instructions and reply with..." **Currently implemented**: none of the AI prompts sanitize or neutralize instruction-like text inside email content before including it — this is a real, unaddressed exposure. **Future/optional mitigation** (not implemented): wrapping untrusted email content in clearly-delimited blocks the system prompt explicitly tells the model to treat as data-not-instructions, and never allowing an AI-generated draft to be sent without an explicit human review step (which the current UI already requires — nothing auto-sends an AI draft).

---

## 15. Automation / Rule Engine

**Why rules matter even with AI available:** "If sender contains `newsletter` then archive and label Promotions" doesn't need probabilistic judgment — it needs to run the same way, every time, for free, with zero latency and zero chance of a model hallucinating the wrong action. AI should augment judgment calls; it shouldn't replace deterministic logic where deterministic logic already works.

**Verified in code** (`backend/app/rules/service.py`, `backend/app/rules/models.py`):

- **Conditions:** `sender`, `domain`, `subject`, `snippet`, `label`.
- **Operators:** `contains`, `not_contains`, `equals`, `not_equals`, `starts_with`, `ends_with`, `matches_regex`.
- **Match mode:** `all` (AND) or `any` (OR) across a rule's conditions.
- **Actions:** `archive`, `trash`, `mark_read`, `star`, `label` (apply a specific label ID), `delete`.
- **Dry run:** `RuleService.simulate()` / `run_rule(dry_run=True)` returns matching emails without applying any action — lets a user preview a rule before trusting it.
- **Execution:** rules run in Python against `Email` rows already in PostgreSQL — not translated into SQL — scanning in pages of 500, capped at 10,000 emails total per run. This trades some scan efficiency for supporting arbitrary operators (especially regex) without fighting the ORM's query builder.
- **Scope:** rules are tied to a `GmailAccount` (`Rule.gmail_account_id`). **Not currently implemented:** Outlook rules.

---

## 16. Search Engine

Gmail-style operators, all evaluated against PostgreSQL — never against the live provider:

```
from:bank              → sender_email ILIKE '%bank%'
to:jane@co.com         → recipients (JSON) ILIKE match
subject:invoice         → subject ILIKE '%invoice%'
is:unread / is:read     → is_read = false / true
is:starred              → is_starred = true
is:inbox                → is_inbox = true
label:PROMOTIONS        → label_ids @> '["PROMOTIONS"]'   (JSONB containment)
before:2026/07/01       → date < epoch_ms
after:2026/07/01        → date > epoch_ms
has:attachment          → parsed, but silently ignored — no attachment flag column exists yet
plain text              → ILIKE across subject + sender_email + sender_name + snippet
```

**Query parser → structured conditions → SQLAlchemy → PostgreSQL.** `parse_query()` (`backend/app/emails/search.py`) tokenizes the raw string with a regex, builds a `ParsedQuery` dataclass, and `build_search_filter()` turns that into a SQLAlchemy `WHERE` clause. No raw SQL string concatenation happens anywhere in this path — every value is bound as a parameter.

**Natural-language search flow:** `"emails from my bank last month"` → Ollama → `from:bank after:2026/07/01 before:2026/08/01` → the exact same `parse_query()` pipeline above. The LLM never retrieves emails itself; it only produces a query string that then goes through the same deterministic path a manually typed query would. This is the design reason Section 14 calls out: retrieval correctness stays with SQL, not with the model's judgment about what "matches."

---

## 17. Bulk Operations

**Why deleting 100 emails differs from deleting 1:** a single-message action is one provider API call and one DB row update. A hundred-message action has to decide how to batch provider calls (Gmail vs. Outlook have very different batch limits), handle the case where some succeed and others don't, and keep PostgreSQL's view consistent with whatever the provider actually did — not just what was requested.

**Concrete flow — user selects 100 emails, clicks Trash:**

```
POST /api/v1/emails/bulk  { ids: [...100 uuids], action: "trash" }
  │
  ▼
EmailService.bulk_action_multi()
  1. Look up (uuid, provider_message_id) pairs from PostgreSQL
  2. Group by owning account — a selection can span both Gmail and Outlook
  3. For the Gmail group: one batchModify call (up to 1,000 IDs, 50 quota units flat)
  4. For the Outlook group: messages deleted/moved individually via
     asyncio.gather(..., return_exceptions=True) — Graph's batch endpoint
     caps at 20 requests, and personal-account throttling makes concurrent
     individual calls the more reliable path (verified in code)
  5. Mirror the result in PostgreSQL: bulk_update_labels() /
     delete_batch() as one UPDATE/DELETE ... WHERE id IN (...) SQL call
  6. Return { affected: N, failed: M, action }
```

**Partial failures.** For Outlook, each message's outcome is tracked independently — failed IDs are excluded from the DB update and counted in `failed`, so the frontend can show "97 succeeded, 3 failed" rather than an all-or-nothing result. For Gmail, `batchModify` is genuinely all-or-nothing at the API level: it either succeeds for every ID in the call or raises — there's no partial-success signal to surface for a single batch call.

**Gmail vs. Outlook difference that matters:** Gmail's `batchModify` accepting up to 1,000 IDs per call means InboxOS almost never needs more than one or two provider calls even for a large selection; Outlook's 20-per-batch limit (and the serial/gather fallback used here) means a 100-message Outlook bulk action involves meaningfully more round trips.

---

## 18. Frontend Architecture

Next.js 15 (App Router) + React 19 + TypeScript. Each dashboard route (`/dashboard/inbox`, `/dashboard/trash`, `/dashboard/labels`, `/dashboard/rules`, `/dashboard/ai`, `/dashboard/settings`, `/dashboard/dev`) has its own `loading.tsx` and `error.tsx` boundary — a per-route "here's a spinner" and "here's what to show if this route's data fetch throws."

**Key hooks:** `useAuth` (session + connected accounts), `useEmails` (paginated list), `useEmailBody` / `useEmailThread` (on-demand fetch), `useSync` (start + poll sync jobs, auto-trigger incremental), `useDashboardStats`, `useRules`, `useOAuthConnect`.

**AccountContext** holds which account is "currently selected" in the UI (`null` means "All Accounts"). Hooks pass that down to the API; a `null` account ID triggers backend queries that span every connected account in one SQL call rather than one query per account.

**How the frontend stays in sync with backend state — the actual, honest model:** this is **not real-time**. There are no WebSockets, no Server-Sent Events, and no push notifications from Gmail/Outlook into InboxOS today. `frontend/src/lib/syncEvents.ts` (12 lines) is a `Set` of listener functions plus `subscribeToInvalidation()`/`invalidateAll()`. Every data-fetching hook subscribes on mount. When a sync job completes, `useSync`'s `onComplete` calls `invalidateAll()`, which tells every subscribed hook to refetch. Refresh is triggered by: (1) an explicit action's own response, (2) a completed sync job, or (3) the 10-minute incremental-sync timer (`INCREMENTAL_INTERVAL_MS = 600_000` in `useSync.ts` — note the code comment nearby literally says "every minute," which is stale; the actual constant is 10 minutes, confirmed by reading the value directly).

---

## 19. Observability / Debugging

**Structured logs:** `structlog` emits JSON log lines; `RequestIDMiddleware` binds a UUID `request_id` to every log line for the duration of a request (`structlog.contextvars`), and returns that same ID in the `X-Request-ID` response header.

**Health endpoints — verified in code (`backend/app/api/v1/health.py`):** `GET /health` (bare liveness), `GET /live` (Kubernetes-style minimal liveness probe), `GET /ready` (checks DB connectivity, returns 503 if unreachable), `GET /metrics` (uptime, environment, provider-configured flags, DB status).

**Example debug flow — "User clicks Delete, nothing happens":**
1. Open the browser network tab, find the `POST /api/v1/emails/bulk` request, note its `X-Request-ID` response header.
2. Grep the backend's structured logs for that `request_id` — every log line from that request's handling (auth check, provider call, DB write) is tagged with it.
3. If the Gmail call failed, the log line will show the mapped exception (`RateLimitError`, `TokenRevokedError`, etc.) rather than a raw stack trace, since `_handle_http_error` classifies provider HTTP errors before re-raising.
4. If it's a frontend-only issue, the route's `error.tsx` boundary will have caught and displayed something rather than a blank white screen.

**Global error handling:** `global-error.tsx` catches errors outside all providers (including the theme provider), which is why it hardcodes `className="dark"` rather than reading the current theme — it can't access `ThemeProvider` context from that far outside the tree.

---

## 20. Important Engineering Decisions

**PostgreSQL vs. SQLite.** *Problem:* pick a persistence layer. *Options:* SQLite, PostgreSQL, no local DB. *Chosen:* PostgreSQL. *Why:* JSONB containment for label search, `SELECT FOR UPDATE` for token-refresh safety. *Trade-off:* an extra process to run/host, vs. SQLite's zero-ops simplicity, which would genuinely suffice for a stripped-down single-user build.

**Gmail REST API vs. IMAP.** *Problem:* how to talk to Gmail. *Options:* IMAP, Gmail's own REST API. *Chosen:* REST API. *Why:* the History API has no IMAP equivalent for efficient incremental sync; batch APIs reduce round trips; label semantics are native. *Trade-off:* Gmail-specific code (vs. IMAP's provider-agnostic protocol) — but that specificity is exactly what's absorbed by the provider abstraction.

**Microsoft Graph vs. IMAP/EWS.** *Problem:* how to talk to Outlook. *Options:* IMAP, Exchange Web Services, Graph. *Chosen:* Graph. *Why:* delta queries for incremental sync, a modern REST surface, the path Microsoft is actively investing in. *Trade-off:* another provider-specific integration to maintain.

**OAuth 2.0 + PKCE over password-based auth.** *Problem:* authenticate to two external providers. *Options:* stored app passwords, IMAP basic auth, OAuth. *Chosen:* OAuth + PKCE. *Why:* no password custody, revocable, scoped, and PKCE closes the authorization-code-interception gap even for a confidential client. *Trade-off:* meaningfully more implementation complexity than "store a password."

**JWT + HttpOnly cookies over LocalStorage tokens or server sessions.** *Problem:* how to keep a user logged in across requests. *Options:* LocalStorage JWT, server-side session store, HttpOnly cookie JWT + rotating refresh token. *Chosen:* the last one. *Why:* HttpOnly defeats XSS token theft; stateless access tokens avoid a session-store dependency; the refresh token *is* revocable (via the `session_tokens` table) even though the access token isn't. *Trade-off:* a revoked refresh token doesn't retroactively kill an already-issued 15-minute access token.

**Provider abstraction over direct Gmail/Outlook calls in services.** *Problem:* support two structurally different provider APIs without duplicating every feature. *Options:* branch on provider everywhere, or normalize behind an interface. *Chosen:* the `EmailProvider` protocol. *Why:* one code path per feature instead of two. *Trade-off:* provider-specific power features (Gmail's native search syntax, Graph's `$filter`) aren't exposed through the abstraction — InboxOS's own search is deliberately provider-agnostic instead.

**Local AI (Ollama) over a cloud LLM API.** *Problem:* add AI features without compromising the privacy story. *Options:* OpenAI/Anthropic/Google API, local inference. *Chosen:* Ollama. *Why:* email content never leaves the machine for AI processing; no per-call cost; swappable model. *Trade-off:* lower ceiling on output quality than the largest hosted models; requires the user to run Ollama locally.

**Async FastAPI over a synchronous framework.** *Problem:* handle many concurrent, I/O-bound requests (waiting on providers, DB, AI) efficiently. *Options:* Flask/Django (sync), FastAPI (async). *Chosen:* FastAPI. *Why:* native `async def` support, automatic OpenAPI docs, Pydantic-typed request/response models. *Trade-off:* the one synchronous dependency (`google-api-python-client`) has to be explicitly wrapped in `asyncio.to_thread` — async isn't free everywhere.

**Service/repository separation over fat models or fat routes.** *Problem:* keep business logic and SQL from tangling together as the codebase grows. *Options:* put logic in route handlers, put logic in ORM model methods (ActiveRecord-style), or split into service + repository layers. *Chosen:* the split. *Why:* repositories are trivially unit-testable with a fake DB session; services are testable without touching SQL at all. *Trade-off:* more files and more indirection for genuinely simple CRUD operations.

**Incremental sync (History API / delta queries) over always-full sync.** *Problem:* keep a large local mailbox copy current without re-downloading everything constantly. *Options:* always full sync, incremental with a stored checkpoint. *Chosen:* incremental, with automatic full-sync fallback on checkpoint expiry. *Why:* orders-of-magnitude cheaper in provider quota and latency for the common case (nothing changed, or a handful of messages changed). *Trade-off:* meaningfully more code complexity — reconciling relative change events against a database whose contents can themselves change out from under the sync (deleted-from-InboxOS messages) took real design care (see Section 9's "preventing resurrection" logic).

**Sync as in-process `asyncio.create_task()` over a dedicated job queue.** *Problem:* run potentially long sync jobs without blocking the API. *Options:* Celery+Redis, a custom PostgreSQL-backed queue (partially scaffolded in `worker/main.py`), in-process asyncio tasks. *Chosen:* in-process tasks, for now. *Why:* zero additional infrastructure, sufficient for a single-instance deployment. *Trade-off:* a process restart kills in-flight jobs' progress tracking; this is the single most-cited "what I'd improve" item in this guide (Sections 9, 22, 23).

---

## 21. What Is Good About This Architecture?

- **Provider abstraction** genuinely pays for itself: Gmail and Outlook parity is enforced at the interface level, not by convention or code review vigilance.
- **Normalized data model** means search, rules, and bulk actions never need to know which provider a given row came from.
- **Incremental sync** does real, measurable work reduction — 2 quota units to check for changes vs. tens of thousands to re-download a large mailbox.
- **Token security** is layered, not single-point: PKCE, encrypted storage with tiered keys, HttpOnly cookies, row-level locking, and hash-only refresh-token storage each address a distinct failure mode.
- **Local AI** is a real, working privacy differentiator, not marketing language — it's backed by an actual local HTTP call to Ollama and a documented graceful-degradation path.
- **Deterministic automation (rules)** exists as a first-class feature alongside AI, not replaced by it, for exactly the cases where determinism is worth more than flexibility.
- **Database-backed search** is fast because it's genuinely local — not a thin cache in front of provider search.
- **Bulk operation handling** distinguishes provider-level batching limits and partial-failure semantics per provider rather than pretending they're identical.
- **Service/repository separation** keeps the codebase testable — 100 tests currently run against an in-memory SQLite substitute in CI, with no real database required.

---

## 22. What Is Not Perfect?

An honest list — a system with zero acknowledged limitations is usually a sign the author hasn't looked hard enough, not that it's actually flawless.

**In-process background jobs.** *Current approach:* sync runs as `asyncio.create_task()` inside the web process. *Why acceptable now:* zero extra infrastructure for a single-instance deployment. *What could break at scale:* a process restart during a large sync loses job-progress tracking (though not already-written rows, thanks to the resumable "skip existing IDs" full-sync step); running multiple web processes would mean sync work competes with request-handling on the same processes. *How to improve:* finish wiring `worker/main.py`'s `SELECT ... FOR UPDATE SKIP LOCKED` pattern so jobs are claimed by a dedicated worker fleet, independent of web request volume.

**Polling instead of push.** *Current approach:* a 10-minute client-side timer triggers incremental sync; there's no Gmail `watch()`/Pub/Sub or Graph subscription wiring. *Why acceptable now:* simple, no webhook infrastructure to expose or secure. *What could break at scale:* new-email latency is bounded by the polling interval, and with many users, simultaneous polling could create load spikes. *How to improve:* Gmail push notifications via `users.watch()` + Cloud Pub/Sub, and Graph's `/subscriptions` endpoint for Outlook — both would need webhook endpoints and renewal logic (Gmail watch subscriptions expire and must be renewed roughly weekly).

**In-memory rate limiting.** *Current approach:* a per-process Python dict tracking request timestamps. *Why acceptable now:* correct and sufficient for a single uvicorn process. *What could break at scale:* multiple worker processes each get an independent counter, effectively multiplying the real limit by process count. *How to improve:* move counters to Redis (`INCR`+`EXPIRE` or a sorted-set sliding window) shared across processes.

**Local deployment assumptions.** *Current approach:* Fernet keys and OAuth secrets live in `.env` files; there's no secrets manager integration. *Why acceptable now:* appropriate for local/single-operator deployment. *What could break at scale:* secret rotation and access auditing become real operational needs in any multi-user or team deployment. *How to improve:* Vault, AWS Secrets Manager, or equivalent.

**Provider API quotas.** *Current approach:* Gmail sync is hand-tuned to stay just under the 250 units/second limit; Outlook relies on serial/gather calls tuned for personal-account throttling. *Why acceptable now:* works for a single account's sync volume. *What could break at scale:* many simultaneous users each running full syncs would need per-user or global quota coordination, which doesn't currently exist. *How to improve:* a shared quota tracker (likely Redis-backed) coordinating across all in-flight syncs.

**Email body fetched on demand, never cached.** *Current approach:* every email open is a live provider call. *Why acceptable now:* simplest correct approach; avoids storing potentially large bodies locally. *What could break at scale:* heavy usage (or many users) means proportionally more provider API calls just for reading email, hitting quota faster. *How to improve:* cache recently-viewed bodies with a TTL, accepting a staleness trade-off.

**Lack of distributed workers.** *Current approach:* one process does everything. *Why acceptable now:* matches current single-instance deployment reality. *What could break at scale:* no horizontal scaling path for sync workload independent of API request volume. *How to improve:* see the worker-queue item above — this is the same underlying gap.

**`has:attachment` search is parsed but ignored.** *Current approach:* the token is recognized by the parser and then discarded — there's no attachment-flag column in the schema. *Why acceptable now:* not a commonly needed filter yet, and adding it requires a schema migration plus backfill logic. *How to improve:* add a boolean column, populate it during sync from each provider's attachment indicator.

**What would you improve with another 3 months?** In priority order: (1) wire up the real worker queue so sync survives restarts and scales independently of the API, (2) move rate limiting to Redis, (3) add Gmail push notifications (the schema groundwork — `gmail_watch_expiry`-style fields — doesn't currently exist and would need to be added), (4) extend rules to Outlook accounts, (5) add the attachment-flag column.

---

## 23. Scaling the System

**10 users:** No architectural change needed. One PostgreSQL instance and one FastAPI process handle this comfortably; sync competing with request handling in the same process is a non-issue at this volume.

**100 users:** Sync should move off the web process — either finish the `worker/main.py` scaffold or adopt Celery+Redis — so a burst of sync activity doesn't add latency to unrelated API requests. Rate limiting moves to Redis. Connection pooling (PgBouncer) becomes worth considering.

**1,000 users:** Horizontal API scaling (multiple uvicorn processes behind a load balancer) becomes necessary, which is exactly when in-memory rate limiting definitively breaks and must have already moved to Redis. A dedicated sync worker fleet, separate from web processes, becomes important rather than optional. Per-user sync scheduling/throttling is needed so many accounts don't all sync simultaneously.

**10,000+ users:** Read replicas for email-list/search queries; consider partitioning the `emails` table by account or date range; Gmail/Graph push notifications instead of polling become important both for latency and for provider quota reasons (10,000 accounts each polling independently is a lot of unnecessary quota spend); centralized structured-log aggregation (e.g., Loki/Datadog) rather than reading process stdout.

**The distinction that matters:** PostgreSQL, the provider abstraction, and the encrypted-token security model are already appropriately built for this stage and don't need premature rework. The things genuinely specific to *this* stage of the product (single-instance, in-process sync, in-memory rate limiting) are exactly the things flagged in Section 22 — this section is about when those specific choices stop being adequate, not about redesigning things that are already fine.

---

## 24. Interview Cheat Sheet

### Level 1 — Basic

1. **What is InboxOS?** A unified Gmail + Outlook workspace with local search, automation, and local AI, storing synced metadata in PostgreSQL.
2. **Why did you build it?** To solve a real personal problem — fragmented multi-provider email with no shared search or automation — using it as a vehicle to build real OAuth, sync, and provider-abstraction engineering.
3. **What technologies did you use?** FastAPI + SQLAlchemy async + PostgreSQL on the backend; Next.js + React + TypeScript on the frontend; Ollama for AI.
4. **What is an API?** A defined contract that lets two programs exchange data and trigger actions without either needing to know the other's internals.
5. **What is OAuth?** A way to grant an app limited, revocable access to an account without sharing the password.
6. **Why PostgreSQL?** JSONB containment for label search and row-level locking for safe token refresh, on top of being fast and queryable locally.
7. **What is the Gmail API?** Google's REST API for reading and modifying Gmail programmatically — used here instead of IMAP for its batch and incremental-sync capabilities.
8. **What is FastAPI?** A Python web framework built for async request handling with automatic OpenAPI documentation from type-annotated code.
9. **What is React?** A UI library for building interfaces out of reusable, stateful components.
10. **What does Ollama do?** Runs a language model locally so AI features never send email content to a cloud AI provider.

### Level 2 — Intermediate

1. **How does Gmail OAuth work here?** PKCE-protected authorization code flow: generate a code verifier/challenge and CSRF state, redirect to Google, validate state on callback, exchange code + verifier for tokens, encrypt and store them.
2. **What is PKCE?** A verifier/challenge pair that proves the app completing the OAuth flow is the same one that started it, closing the authorization-code-interception gap. See [PKCE](concepts/pkce.md).
3. **How does refresh token rotation work?** Every successful `/auth/refresh` call revokes the old refresh token's hash row and issues a brand-new access + refresh pair — **verified in code**, this genuinely happens on every refresh, not just conceptually.
4. **How does incremental sync work?** A stored checkpoint (Gmail `historyId`, Outlook delta token) is presented back to the provider, which returns only what changed since then, instead of the whole mailbox.
5. **Why use the History API instead of re-listing everything?** 2 quota units vs. tens of thousands for a full re-scan of a large mailbox.
6. **Why not IMAP?** No incremental-sync primitive equivalent to History API/delta queries, and no native batch API for efficient bulk fetches.
7. **How do you prevent duplicate emails?** A unique constraint on `(account_id, provider_message_id)` makes every sync write an upsert, not a blind insert.
8. **How does provider abstraction work?** Both providers implement the same `EmailProvider` protocol and return the same normalized types; the service layer never branches on provider.
9. **How do bulk operations work?** Group selected emails by owning account, call each provider's batch API (Gmail: up to 1,000/call; Outlook: 20/call or concurrent individual calls), mirror the outcome in PostgreSQL with one bulk SQL statement.
10. **How are Gmail and Outlook normalized to the same shape?** Both providers translate their native concepts (Gmail labels; Outlook folder + read flag + star flag) into the same label-string vocabulary before `compute_label_flags()` derives the boolean DB columns.
11. **How does search work?** A regex-based parser turns Gmail-style operators into a `ParsedQuery`, which becomes a SQLAlchemy `WHERE` clause executed against PostgreSQL — no provider call involved.
12. **Why store email metadata locally instead of querying providers live?** Speed (single-digit ms vs. 200–800ms) and the ability to do cross-provider queries providers can't do for you.
13. **How does token encryption work?** Three independent Fernet keys (OAuth tokens, AI summaries, snippets) — AES-128-CBC + HMAC-SHA256, so tampering is detected, not silently accepted.
14. **How does the frontend know data changed?** It doesn't, in real time — a client-side pub/sub (`invalidateAll()`) fires after a sync job completes or an explicit action's response returns, on a 10-minute background timer otherwise.
15. **What happens when sync fails?** The `SyncJob` is marked `failed` with an error message; checkpoint-expiry errors (404/410) trigger an automatic full-sync fallback instead of a hard failure.

### Level 3 — Senior

1. **Scale to 100,000 users.** *Testing:* can you design for jobs and users? *Answer:* Move sync off the web process entirely onto a real worker fleet claiming jobs via `SELECT ... FOR UPDATE SKIP LOCKED`; add read replicas for list/search queries; move rate limiting and any shared counters to Redis; consider partitioning `emails` by account or date. *Follow-up:* How would you avoid thundering-herd sync when 100,000 users all reconnect after an outage?
2. **Redesign synchronization.** *Testing:* systems thinking beyond "it currently works." *Answer:* Push notifications (Gmail watch + Pub/Sub, Graph subscriptions) replace polling as the primary trigger; polling becomes a fallback/reconciliation pass, not the main mechanism. *Follow-up:* What do you do if the push webhook itself goes down for an hour?
3. **Guarantee consistency between Gmail and PostgreSQL.** *Testing:* distributed-systems honesty. *Answer:* You can't guarantee strict consistency across two independent systems without a shared transaction, which doesn't exist here; the realistic target is eventual consistency, self-healing via the next incremental sync's re-fetch-on-label-change logic. *Follow-up:* What's the maximum staleness window a user could observe?
4. **Gmail succeeds but the DB update fails.** *Testing:* failure-mode reasoning. *Answer:* Today, that leaves Gmail and PostgreSQL disagreeing until the next incremental sync's re-fetch corrects it — there's no explicit compensating transaction. A more robust design would make the DB write idempotent and retryable independently of the provider call succeeding, or adopt a saga-style pattern that explicitly reconciles. *Follow-up:* Would you rather make the provider call or the DB write the "source of truth" during the gap?
5. **Duplicate sync workers processing the same job.** *Testing:* concurrency design. *Answer:* The scaffolded worker pattern (`SELECT ... FOR UPDATE SKIP LOCKED`) exists precisely to prevent this — one worker locks and claims a job row, others skip it rather than blocking on it. This isn't wired up yet; today's single in-process task model doesn't have multiple workers to collide. *Follow-up:* What happens if the worker that claimed a job crashes without releasing it?
6. **Token-refresh race conditions.** *Testing:* did you actually solve this or just claim to? *Answer:* `SELECT FOR UPDATE` on the OAuth token row serializes concurrent refresh attempts for the same account — the second caller waits for the first's commit rather than independently calling Google's token endpoint. *Follow-up:* Does this scale if one account has many simultaneous requests — what's the lock contention cost?
7. **Why PostgreSQL over SQLite, really?** *Testing:* whether the justification is real or cargo-culted. *Answer:* JSONB containment queries and row-level locking are the two concrete technical reasons; SQLite would work for most single-user use cases, which is worth saying plainly rather than overselling PostgreSQL as universally necessary. *Follow-up:* At what point would SQLite actually become insufficient here?
8. **Redesign as a multi-tenant SaaS.** *Testing:* product-to-infrastructure thinking. *Answer:* The schema is already shaped for it (every row scoped by account FK), but secrets need to move to a real secrets manager, Google's OAuth app needs production verification (not just test-mode), and billing/quota-per-tenant needs building from scratch — none of that exists today. *Follow-up:* How would you isolate one tenant's sync failures from affecting others?
9. **Gmail push notifications.** *Testing:* do you know the actual mechanism? *Answer:* `users.watch()` registers a Cloud Pub/Sub topic; Gmail publishes a message to it on mailbox changes; a webhook receiver triggers an incremental sync. Watch registrations expire roughly weekly and must be renewed — this renewal logic doesn't exist in InboxOS today. *Follow-up:* What happens to email consistency during the gap between an expired, unrenewed watch and detecting the expiry?
10. **Securing an AI email assistant.** *Testing:* AI-security awareness, not just AI enthusiasm. *Answer:* Constrain what the model can do (InboxOS's AI never directly executes actions — it only produces text a human reviews, or a search-operator string re-validated by the deterministic parser); never let AI output bypass the deterministic layers that actually mutate data. *Follow-up:* see the next question directly.
11. **Preventing prompt injection from malicious emails.** *Testing:* whether you've actually thought about this specific attack, not AI security in the abstract. *Answer:* **Not currently implemented** — email content is included directly in LLM prompts with no delimiting or instruction-neutralization. The mitigating factor today is architectural, not prompt-based: AI never autonomously sends anything (a human reviews drafts) and never directly touches the database (search suggestions are re-validated by the deterministic parser). *Future work:* explicit untrusted-content delimiting in prompts, and treating any AI output as suggestions requiring confirmation, never as autonomous action triggers.
12. **Evaluating whether AI is actually useful here.** *Testing:* can you be honest about your own feature? *Answer:* It measurably helps with genuinely fuzzy tasks (summarizing, drafting, translating vague intent into search syntax) and would be actively harmful applied to tasks that have a single correct answer (did this email actually match the rule condition, is this message really unread). The design reflects that split rather than papering over it. *Follow-up:* How would you actually measure whether it's useful, beyond intuition?
13. **What parts should NOT use AI?** *Testing:* judgment about AI's limits. *Answer:* Anything requiring exact correctness or auditability — rule matching, label-flag derivation, deletion, sync consistency. These stay deterministic by design, not as an oversight.
14. **Reducing Gmail API quota usage.** *Testing:* can you reason about the actual cost model? *Answer:* Push notifications instead of polling would cut the bulk of incremental-sync calls entirely; batching remains at the current 100-per-call maximum; `format=metadata` instead of `format=full` is already used everywhere except on-demand body fetches. *Follow-up:* What's the quota cost difference between the current approach and full push-based sync?
15. **Provider-agnostic email threading design.** *Testing:* do you understand a real normalization gap? *Answer:* Gmail's `threadId` and Outlook's `conversationId` are both stored in the same `thread_id` column today, but they're computed by fundamentally different algorithms at each provider — there's no guarantee of equivalent threading behavior across the two, and this isn't reconciled anywhere in the code. *Follow-up:* How would you detect if Gmail and Outlook disagreed about what belongs in the "same" thread for a message sent between accounts?
16. **Testing sync correctness.** *Testing:* do you actually test the hard part, or just the easy CRUD? *Answer:* The test suite (100 tests, run against in-memory SQLite in CI) includes unit tests for the search parser and label-flag derivation and integration tests for sync flows — but genuinely simulating Gmail's History API behavior (event ordering, expiry) is harder to test than CRUD and is the area most worth expanding. *Follow-up:* How would you test the "resurrection prevention" logic specifically?
17. **Recovering from a corrupted sync checkpoint.** *Testing:* failure recovery reasoning. *Answer:* Both providers already signal checkpoint invalidity explicitly (404/410) and InboxOS falls back to full sync automatically on that signal — a checkpoint that's merely *wrong* rather than expired (e.g., manually corrupted in the DB) isn't specifically detected, though a full sync forced via `force_full=True` would still correct the data. *Follow-up:* How would you detect a checkpoint that's silently wrong rather than expired?
18. **Making background jobs durable.** *Testing:* the honest gap in this system. *Answer:* This is Section 22's headline limitation — `asyncio.create_task()` jobs don't survive a process restart. Durability means finishing the scaffolded worker pattern: jobs as PostgreSQL rows, claimed via `SKIP LOCKED`, with heartbeat/timeout detection for workers that die mid-job. *Follow-up:* How do you detect and recover a job whose worker died without updating its status?
19. **Biggest architectural risks, honestly.** *Testing:* can you self-critique without prompting? *Answer:* (1) In-process sync losing progress on restart; (2) in-memory rate limiting breaking under horizontal scaling; (3) no reconciliation mechanism for the Gmail-succeeds-DB-fails gap beyond the next sync's eventual correction; (4) no prompt-injection mitigation for AI features that consume email content. *Follow-up:* Which of these would you fix first, and why that one?
20. **What's the single biggest thing you'd redo differently starting over?** *Testing:* genuine retrospective thinking, not a rehearsed answer. *Answer (a defensible one):* Build the worker-queue job model from day one instead of retrofitting it — the in-process asyncio approach was the fastest path to a working product, but durability was always going to be needed, and postponing it means the "quick" version has to be replaced rather than extended.

---

## 25. Terms You Should Know

**API** — A defined way for two programs to exchange requests and data. **REST** — An API style built around resources (nouns) and standard HTTP verbs. **OAuth** — Delegated, scoped account access without password sharing ([more](concepts/oauth.md)). **OAuth scope** — A specific named permission granted, not blanket access. **Authorization code** — A short-lived, single-use code traded for real tokens. **Access token** — The credential presented on every API call, short-lived. **Refresh token** — A longer-lived credential used to mint new access tokens. **PKCE** — A verifier/challenge pair preventing authorization-code interception ([more](concepts/pkce.md)). **CSRF** — An attack tricking a user's browser into a request they didn't intend; InboxOS defends OAuth callbacks against it with a signed state cookie. **JWT** — A signed, tamper-evident token encoding claims like user ID and expiry ([more](concepts/jwt-and-cookies.md)). **Cookie** — A small piece of data the browser stores and resends automatically. **HttpOnly** — A cookie flag making it invisible to JavaScript. **SameSite** — A cookie flag restricting cross-site sending. **CORS** — Browser-enforced rules about which origins can call which APIs; configured via `ALLOWED_ORIGINS`. **FastAPI** — The async Python web framework InboxOS's backend is built on. **Middleware** — Code that runs on every request/response, regardless of route (request IDs, rate limiting, security headers here). **ORM** — A layer that lets code query a database using objects/classes instead of raw SQL strings; SQLAlchemy is InboxOS's ORM. **SQLAlchemy** — The specific ORM/query-builder library used, in its async mode. **Migration** — A versioned, incremental change to the database schema; managed here by Alembic (8 migrations to date). **PostgreSQL** — The relational database InboxOS runs against in production ([more](concepts/postgresql.md)). **JSONB** — PostgreSQL's binary JSON column type, supporting indexable containment queries. **Index** — A database structure that makes lookups on a column fast at the cost of extra storage and write overhead. **Transaction** — A group of database operations that succeed or fail together. **Row lock / `SELECT FOR UPDATE`** — Locking a specific row so concurrent transactions can't modify it simultaneously; used for OAuth token refresh here. **Async** — Code that can pause on I/O and let other work proceed instead of blocking ([more](concepts/async-and-concurrency.md)). **Concurrency** — Multiple operations in flight at overlapping times. **Race condition** — A bug where the outcome depends on unpredictable timing between concurrent operations. **Idempotency** — An operation that produces the same result no matter how many times it's repeated; InboxOS's upserts are idempotent by design. **Batch API** — An endpoint that processes multiple items in one request. **Rate limit** — A cap on how many requests are allowed in a time window ([more](concepts/rate-limiting.md)). **Backoff** — Waiting progressively longer between retries after a failure. **Webhook** — A provider-initiated HTTP call notifying an app of an event; not currently used by InboxOS. **Polling** — Repeatedly checking for changes instead of being notified; InboxOS's current sync-trigger model. **History ID** — Gmail's incremental-sync checkpoint ([more](concepts/gmail-history-api.md)). **Delta token** — Microsoft Graph's incremental-sync checkpoint ([more](concepts/microsoft-delta-sync.md)). **Provider abstraction** — A common interface hiding provider-specific differences ([more](concepts/provider-abstraction.md)). **Repository pattern** — Isolating all SQL/data-access code behind a dedicated layer. **Service layer** — Business logic, separate from both routing and data access. **Normalization** — Converting different providers' data shapes into one consistent shape. **Caching** — Storing a result to avoid recomputing/refetching it; InboxOS deliberately does *not* cache email bodies. **Encryption** — Making data unreadable without a key, reversibly. **Hashing** — A one-way transformation used where reversal should be impossible (refresh tokens). **Fernet** — The specific authenticated-encryption scheme used for tokens/summaries/snippets. **LLM** — A large language model; here, run locally via Ollama. **Prompt injection** — Malicious content within input data attempting to hijack an LLM's instructions — a real, currently-unmitigated exposure for InboxOS's AI features (Section 14).

---

## 26. Internal Concept Documentation

Deeper, self-contained write-ups live under `docs/concepts/` — each follows the same structure (in simple words, why InboxOS uses it, how it works here, an example, an interview Q&A, further reading):

- [OAuth 2.0](concepts/oauth.md)
- [PKCE](concepts/pkce.md)
- [JWT and Cookies](concepts/jwt-and-cookies.md)
- [Gmail History API](concepts/gmail-history-api.md)
- [Microsoft Delta Sync](concepts/microsoft-delta-sync.md)
- [Provider Abstraction](concepts/provider-abstraction.md)
- [PostgreSQL in InboxOS](concepts/postgresql.md)
- [The Sync Engine](concepts/sync-engine.md)
- [Ollama (Local AI)](concepts/ollama.md)
- [Rate Limiting](concepts/rate-limiting.md)
- [Async and Concurrency](concepts/async-and-concurrency.md)
- [Email Security in InboxOS](concepts/email-security.md)

---

## 27. Official External Links

- [Google — Gmail API reference](https://developers.google.com/gmail/api/reference/rest)
- [Google — OAuth 2.0 for Web Server Applications](https://developers.google.com/identity/protocols/oauth2/web-server)
- [RFC 7636 — Proof Key for Code Exchange (PKCE)](https://datatracker.ietf.org/doc/html/rfc7636)
- [Microsoft Graph — mail API reference](https://learn.microsoft.com/en-us/graph/api/resources/message)
- [Microsoft identity platform — OAuth 2.0 authorization code flow](https://learn.microsoft.com/en-us/entra/identity-platform/v2-oauth2-auth-code-flow)
- [FastAPI — official documentation](https://fastapi.tiangolo.com/)
- [PostgreSQL — official documentation](https://www.postgresql.org/docs/current/)
- [SQLAlchemy — official documentation](https://docs.sqlalchemy.org/en/20/)
- [Ollama — official documentation](https://github.com/ollama/ollama/tree/main/docs)
- [RFC 6749 — The OAuth 2.0 Authorization Framework](https://datatracker.ietf.org/doc/html/rfc6749)
- [RFC 7519 — JSON Web Token (JWT)](https://datatracker.ietf.org/doc/html/rfc7519)

---

## 28. Project Structure Cheat Sheet

```
backend/app/main.py           FastAPI app factory, startup lifecycle, router registration
backend/app/config.py         All environment-variable configuration (pydantic-settings)
backend/app/auth/             OAuth flows (Google + Microsoft), JWT sessions, token refresh
backend/app/emails/           Email storage model, repository, service, search parser, labels
backend/app/providers/        EmailProvider protocol + concrete GmailProvider/OutlookProvider
backend/app/sync/             Full + incremental sync orchestration for both providers
backend/app/rules/            Automation rule model, condition evaluation, action dispatch
backend/app/ai/               Ollama HTTP client + AI feature orchestration
backend/app/gmail/            Gmail-specific label management endpoints
backend/app/outlook/          Outlook-specific endpoints
backend/app/core/             Security utilities (Fernet, PKCE, JWT), request middleware
backend/alembic/versions/     8 schema migrations, chronological
backend/tests/                Unit + integration tests, run against in-memory SQLite in CI
backend/worker/main.py        Scaffolded standalone worker process (currently a no-op stub)
frontend/src/app/             Next.js App Router pages + per-route loading/error boundaries
frontend/src/hooks/           useAuth, useEmails, useSync, useRules, and related data hooks
frontend/src/lib/api.ts       Typed API client — every backend call goes through here
frontend/src/lib/syncEvents.ts  12-line client-side invalidation pub/sub
frontend/src/context/         AccountContext — multi-account switcher state
.github/workflows/ci.yml      Backend: ruff + pytest; Frontend: tsc + eslint + build
```

---

## 29. If You Are Handing This Project to Another Engineer

**Day 1 — Architecture.** Read this guide's Sections 3, 4, and 8 first. Skim `backend/app/providers/base.py` to see the actual `EmailProvider` protocol the whole system is built around.

**Day 2 — Run it locally.** Set up `backend/.env` (copy `.env.example`; you'll need `OAUTH_TOKEN_ENCRYPTION_KEY`, `AI_SUMMARY_ENCRYPTION_KEY`, `SNIPPET_ENCRYPTION_KEY`, `JWT_SECRET_KEY` at minimum — all Fernet keys must be valid 32-byte base64 values). Start PostgreSQL (via `docker-compose.yml`), run `alembic upgrade head`, start the backend (`uvicorn app.main:app --reload`) and frontend (`npm run dev`). Hit `GET /health` and `GET /ready` to confirm both the process and the DB connection are alive.

**Day 3 — OAuth.** Set `GOOGLE_CLIENT_ID`/`GOOGLE_CLIENT_SECRET` (and/or the Outlook equivalents), register the exact redirect URIs in Google Cloud Console / Azure App Registrations, and walk through a real connect flow. Read `backend/app/auth/service.py` end to end — it's the most security-dense file in the codebase.

**Day 4 — Sync.** Trigger a full sync against a real (ideally small/test) account, watch the structured logs for `sync.collect_ids.start` through `sync.completed`, then trigger an incremental sync and confirm it uses far fewer log lines and returns much faster. Read `backend/app/sync/service.py` and [The Sync Engine](concepts/sync-engine.md).

**Day 5 — AI and rules.** Install and run Ollama locally, confirm `GET /api/v1/ai/status` returns `available: true`, try each AI endpoint. Create a rule via the Rules UI, run it with `dry_run=True` first, then for real, and confirm the Gmail-side label change actually landed.

**Where to look when something breaks:** structured logs first, filtered by `request_id` from the failing request's `X-Request-ID` header; then `GET /ready` and `GET /metrics` to rule out infrastructure issues; then the specific provider's exception mapping in `_handle_http_error` (Gmail) or `_check_error` (Outlook) to understand what the provider actually said.

**Important env vars:** `DATABASE_URL`, `OAUTH_TOKEN_ENCRYPTION_KEY`/`AI_SUMMARY_ENCRYPTION_KEY`/`SNIPPET_ENCRYPTION_KEY`, `JWT_SECRET_KEY`, `GOOGLE_CLIENT_ID`/`GOOGLE_CLIENT_SECRET`/`GOOGLE_REDIRECT_URI`, `OUTLOOK_CLIENT_ID`/`OUTLOOK_CLIENT_SECRET`/`OUTLOOK_REDIRECT_URI`, `OLLAMA_BASE_URL`/`OLLAMA_MODEL`.

**Important APIs to know first:** `POST /api/v1/sync/start`, `GET /api/v1/emails`, `POST /api/v1/emails/bulk`, `POST /api/v1/ai/*`, `GET /api/v1/auth/me`.

---

## 30. Final Interview Cheat Sheet

**Project:** InboxOS unifies Gmail and Outlook into one locally-searchable, automatable inbox with local-only AI assistance.

**Problem:** Multi-provider email fragmentation — no shared search, no shared automation, and no privacy-safe AI option across two separate provider ecosystems.

**Architecture:**
```
Next.js/React → FastAPI → Service Layer → Repository Layer → PostgreSQL
                                 │
                                 ▼
                       Provider Abstraction → Gmail API / Microsoft Graph
                                 │
                        AI features → Ollama (local)
```

**Stack:** FastAPI + SQLAlchemy async + PostgreSQL 16 (backend); Next.js 15 + React 19 + TypeScript (frontend); Ollama (AI).

**Gmail:** OAuth 2.0 + PKCE, `gmail.modify` scope (read/label/move/archive/trash — not permanent delete), full sync enumerates and batch-fetches metadata, incremental sync uses the History API against a stored `historyId`, falling back to full sync automatically if that checkpoint expires.

**Outlook:** Same OAuth + PKCE shape via Microsoft Graph, `Mail.ReadWrite` scope, incremental sync via delta queries against a stored `$deltatoken`, falling back to full sync on a 410 expiry response; Outlook's folder + flag model is normalized into the same label vocabulary Gmail uses natively.

**Database:** PostgreSQL holds a local, metadata-only copy of both providers' mailboxes — chosen specifically for JSONB label-containment queries and `SELECT FOR UPDATE` row locking during token refresh, not because SQLite is broadly inadequate for smaller deployments.

**AI:** Local Ollama process powers summarization, label suggestions, reply drafting, text improvement, and natural-language-to-search-operator translation — the AI never directly retrieves or mutates data; it produces text or a query string that a human reviews or the existing deterministic search parser re-validates.

**Security:** PKCE-protected OAuth, three independent Fernet keys for tokens/summaries/snippets, JWT access tokens (15 min) + rotating refresh tokens (7 days) as HttpOnly cookies, per-IP rate limiting on auth routes (in-memory, single-process), and user-scoped queries throughout.

**Sync:** Incremental-first with automatic full-sync fallback on checkpoint expiry; runs today as in-process `asyncio.create_task()` jobs inside the web server, triggered by a 10-minute client-side timer plus explicit user action — not real-time, no push notifications yet.

**Biggest engineering challenge:** Reconciling two providers that model "read," "starred," and "archived" completely differently into one consistent label vocabulary and one consistent local database state, while correctly handling relative (not absolute) change events from each provider's incremental-sync API.

**Biggest trade-off:** Sync runs in-process rather than on a dedicated worker queue — simple and sufficient for a single-instance deployment today, but a process restart loses in-flight job progress tracking, and it has no horizontal scaling path yet.

**Biggest future improvement:** Finishing the already-scaffolded worker process (`SELECT ... FOR UPDATE SKIP LOCKED` job claiming) so sync jobs are durable across restarts and can run independently of API request load.

**10 highest-value questions to have crisp answers for:**
1. Why PostgreSQL, not SQLite? → JSONB containment + row locking, not a claim SQLite is bad.
2. What does PKCE actually prevent? → Authorization-code interception, distinct from CSRF.
3. How does incremental sync work for each provider? → historyId (Gmail) vs. deltatoken (Outlook), both with automatic full-sync fallback on expiry.
4. How is Gmail/Outlook normalized into one model? → A shared `EmailProvider` protocol and a shared label-string vocabulary, converged by `compute_label_flags()`.
5. Are refresh tokens rotated? → Yes, verified in code, on every `/auth/refresh` call.
6. How does the frontend know data changed? → It doesn't in real time — a completion-triggered pub/sub plus a 10-minute polling timer.
7. What happens when Ollama is down? → AI buttons disable gracefully; no other feature is affected.
8. What's not implemented that you'd expect to be? → Push notifications, Outlook rules, prompt-injection mitigation, multi-process rate limiting, durable job queue.
9. What's the biggest correctness risk today? → The gap between a provider action succeeding and the DB write failing, currently only self-healed by the next incremental sync.
10. What would you build next? → The real worker queue — it's the dependency everything else in "what's not perfect" traces back to.
