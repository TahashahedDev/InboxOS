# Changelog

All notable changes to InboxOS are documented here.

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.0.0/).

---

## [1.0.1] — 2026-08-03 — Data Consistency

### Fixed
- **Label flag logic** — Extracted `compute_label_flags` as a single source of truth in `app/emails/labels.py`; the old duplicated logic in `sync/service.py`, `emails/repository.py`, and `sync/outlook_service.py` now all delegate to it. Gmail and Outlook now use identical is_inbox / is_spam / is_trash / is_read / is_starred rules.
- **Spam count** — Stats query now applies `label_ids @> ['SPAM'] AND NOT label_ids @> ['TRASH']`, matching Gmail's folder count behavior. Emails simultaneously tagged SPAM+TRASH are no longer counted in Spam.
- **Delete Permanently** — Bulk `delete` action now removes the DB row instead of only updating flags. Combined with the incremental sync fix below, permanently deleted emails no longer reappear after sync.
- **Incremental sync re-insertion** — `get_existing_in_set` now filters label-change candidates to emails that still exist in the DB. Permanently deleted message IDs are skipped and never re-inserted.
- **Full sync stale labels (Phase 4b)** — Added stale-label refresh pass: emails present in Gmail's inbox but carrying SPAM or TRASH labels in the DB are re-fetched and upserted with current labels.
- **30 corrupted rows** — Fixed database rows where `is_inbox=True` but label_ids contained TRASH (an invariant violation). All 30 rows corrected to `is_inbox=False`.
- **`unarchive` action** — Now also removes the TRASH label (previously only removed INBOX exclusion), preventing ghost-inbox state.

### Added
- **Trash folder** — `/dashboard/trash` page with Restore and Delete actions; sidebar nav entry added.
- **`restore_trash` bulk action** — Moves emails from Trash back to Inbox via Gmail `batchModify`.
- **Bulk action limit raised** — Maximum emails per bulk request increased from 500 to 1,000.

---

## [1.0.0] — 2026-08-01 — General Availability

### Changed
- Version promoted to 1.0.0 (General Availability)
- Security headers added to all API responses: `X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`, `Permissions-Policy`
- Dev diagnostics page hidden in production builds (development-only sidebar link)
- Version strings updated throughout backend, frontend, and API schema

### Fixed
- `ruff format` applied to all 27 backend files that were out of format
- Import sort order corrected in `auth/router.py`
- Overly long comment in `emails/repository.py` trimmed to fit line limit

### Added
- `LICENSE` (MIT) at repository root
- Dependabot configuration for Python, npm, and GitHub Actions
- GitHub Actions release workflow — auto-creates a GitHub Release on `v*` tag push

---

## [0.1.0] — 2026-07-31 — Initial Release Candidate

### Added

**Multi-provider email**
- Gmail and Microsoft Outlook supported simultaneously in one interface
- Account switcher in top bar — scope to one provider or view All Accounts
- `GET /api/v1/accounts` — lists all connected providers for the current user
- Every email endpoint accepts `?account_id=<uuid>` for per-provider scoping
- Provider-aware bulk actions — emails grouped and dispatched to the correct API

**Sync engine**
- Gmail full sync (History API) + incremental sync (historyId delta)
- Outlook full sync + incremental sync (Microsoft Graph delta queries)
- Independent sync hooks per provider — Gmail and Outlook never block each other
- Personal Microsoft accounts supported (delta queries gracefully degraded)
- Background worker process for async job execution

**Email operations**
- Paginated inbox with search operators: `from:`, `subject:`, `is:`, `label:`, `before:`, `after:`
- Bulk actions: archive, trash, star, mark read/unread, apply/remove label, spam/not-spam
- Full email body fetch (HTML + plain text) directly from provider
- Thread view — full conversation in chronological order
- Compose new email and reply with CC/BCC

**AI features (local, via Ollama)**
- Summarize email
- Draft reply
- Improve writing (6 tone options)
- Natural-language search
- Auto-label suggestions

**Automation**
- Rule engine — condition-based rules (sender, subject, label)
- Simulate mode — dry-run before applying
- Manual rule trigger

**UI**
- Dark / Light / System theme with no flash on load
- Responsive layout (mobile sidebar, collapsible desktop sidebar)
- Keyboard shortcuts: `C` to compose, `⌘K` command palette
- Sync progress stepper with per-phase status

**Infrastructure**
- FastAPI + SQLAlchemy async + asyncpg + PostgreSQL
- Next.js 15 App Router + Tailwind CSS
- 3-tier Fernet encryption for OAuth tokens, AI summaries, email snippets
- PKCE OAuth with HttpOnly cookies — no server-side session table
- SELECT FOR UPDATE prevents concurrent token refresh races
- 99 automated tests (SQLite in-memory — no external services required)
- GitHub Actions CI: ruff + pytest + tsc + eslint + next build

[1.0.1]: https://github.com/TahashahedDev/InboxOS/releases/tag/v1.0.1
[1.0.0]: https://github.com/TahashahedDev/InboxOS/releases/tag/v1.0.0
[0.1.0]: https://github.com/TahashahedDev/InboxOS/releases/tag/v0.1.0
