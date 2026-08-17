# API Reference

All endpoints are under the base URL `http://localhost:8000` and prefixed with `/api/v1` unless noted.

Interactive Swagger UI is available at `http://localhost:8000/docs` when `DEBUG=true` in `backend/.env`.

All protected endpoints require a valid JWT session cookie (`access_token`). Obtain one by completing the OAuth flow.

---

## Health

No authentication required.

| Method | Path | Description |
|--------|------|-------------|
| GET | `/health` | Liveness probe — returns `{"status": "ok"}` |
| GET | `/ready` | Readiness probe — checks DB connectivity |
| GET | `/metrics` | Uptime, version, provider configuration status |

---

## Auth — `/api/v1/auth`

| Method | Path | Description |
|--------|------|-------------|
| GET | `/auth/google` | Begin Google OAuth flow — redirects to Google consent screen |
| GET | `/auth/callback` | Google OAuth callback (registered redirect URI) |
| GET | `/auth/outlook` | Begin Microsoft OAuth flow |
| GET | `/auth/outlook/callback` | Microsoft OAuth callback |
| GET | `/auth/me` | Current user object + all connected accounts |
| POST | `/auth/refresh` | Rotate access + refresh tokens |
| POST | `/auth/logout` | Revoke session cookies |
| DELETE | `/auth/gmail/disconnect` | Disconnect and remove Gmail account |
| DELETE | `/auth/outlook/disconnect` | Disconnect and remove Outlook account |

### `GET /auth/me` response

```json
{
  "user": { "id": "uuid", "email": "user@example.com", "display_name": "Jane", "avatar_url": null, "created_at": "..." },
  "gmail_account": { "id": "uuid", "email": "...", "gmail_history_id": "12345", "last_full_sync_at": "...", ... },
  "outlook_account": null,
  "accounts": [
    { "id": "uuid", "provider": "gmail", "email": "...", "display_name": "Jane" }
  ]
}
```

---

## Accounts — `/api/v1/accounts`

| Method | Path | Description |
|--------|------|-------------|
| GET | `/accounts` | List all connected email accounts for the current user |

### `GET /accounts` response

```json
[
  { "id": "uuid", "provider": "gmail", "email": "user@gmail.com", "display_name": "Jane" }
]
```

---

## Emails — `/api/v1/emails`

All list endpoints accept `?account_id=<uuid>` to scope to one provider. Omit for All Accounts.

### `GET /emails`

Returns a paginated list of emails.

**Query parameters:**

| Parameter | Type | Default | Description |
|-----------|------|---------|-------------|
| `page` | int | 1 | Page number |
| `per_page` | int | 50 | Emails per page |
| `search` | string | — | Full-text or operator search (`from:`, `subject:`, `is:`, `label:`, `before:`, `after:`) |
| `label_id` | string | — | Filter by Gmail label (`INBOX`, `TRASH`, `SPAM`, `STARRED`, or user label ID) |
| `filter` | string | `All` | Category filter: `All`, `Unread`, `Starred`, `Important`, `Promotions`, `Social`, `Updates`, `Jobs`, `Finance`, `Travel`, `Newsletters` |
| `sort` | string | `newest` | `newest` or `oldest` |
| `account_id` | uuid | — | Scope to one connected account |

**Response:**

```json
{
  "emails": [...],
  "total": 1234,
  "page": 1,
  "per_page": 50,
  "pages": 25
}
```

### `GET /emails/stats`

Returns counts by category for the sidebar.

**Response:**

```json
{
  "total": 5000, "unread": 42, "starred": 8, "inbox": 120, "important": 15,
  "promotions": 200, "social": 30, "updates": 50,
  "spam": 0, "trash": 18,
  "jobs": 12, "finance": 5, "travel": 3, "newsletters": 80
}
```

### `GET /emails/search-suggestions`

Returns autocomplete suggestions for search operators.

### `GET /emails/{email_id}`

Returns metadata for a single email (no body).

### `GET /emails/{email_id}/body`

Fetches the full email body from the provider (HTML + plain text + attachments list).

**Response:**

```json
{
  "id": "uuid", "subject": "...", "sender_name": "...", "sender_email": "...",
  "to": ["..."], "cc": [], "reply_to": null, "date": 1700000000000,
  "label_ids": ["INBOX", "UNREAD"],
  "body_html": "<div>...</div>", "body_text": "...",
  "attachments": [{ "id": "...", "name": "report.pdf", "mime_type": "application/pdf", "size": 42000 }]
}
```

### `GET /emails/{email_id}/thread`

Returns all messages in the same thread.

### `GET /emails/{email_id}/attachment/{attachment_id}`

Downloads a single attachment from the provider. Returns the file as a streaming response.

### `POST /emails/bulk`

Apply an action to up to 1,000 emails at once.

**Request body:**

```json
{
  "email_ids": ["uuid1", "uuid2", ...],
  "action": "archive",
  "label_id": null
}
```

**Actions:**

| Action | Effect on Gmail labels | Effect on DB |
|--------|------------------------|--------------|
| `archive` | Remove `INBOX` | `is_inbox=false` |
| `unarchive` | Add `INBOX`, remove `TRASH` | `is_inbox=true` |
| `trash` | Add `TRASH`, remove `INBOX` | `is_inbox=false` |
| `restore_trash` | Add `INBOX`, remove `TRASH` | `is_inbox=true` |
| `delete` | *(no Gmail API call — message stays in Gmail Trash)* | Row deleted from DB |
| `mark_read` | Remove `UNREAD` | `is_read=true` |
| `mark_unread` | Add `UNREAD` | `is_read=false` |
| `star` | Add `STARRED` | `is_starred=true` |
| `unstar` | Remove `STARRED` | `is_starred=false` |
| `spam` | Add `SPAM`, remove `INBOX` | `is_inbox=false` |
| `not_spam` | Remove `SPAM`, add `INBOX` | `is_inbox=true` |
| `apply_label` | Add label (requires `label_id`) | appended to `label_ids` |
| `remove_label` | Remove label (requires `label_id`) | removed from `label_ids` |

**Response:**

```json
{ "affected": 42, "action": "archive", "failed": 0 }
```

### `POST /emails/{email_id}/action`

Same as bulk, but for a single email. Body: `{ "action": "archive" }`.

### `POST /emails/send`

Send a new email.

**Request body:**

```json
{
  "to": ["recipient@example.com"],
  "subject": "Hello",
  "body": "<p>HTML body</p>",
  "cc": [],
  "bcc": [],
  "in_reply_to": null,
  "thread_id": null
}
```

### `POST /emails/{email_id}/reply`

Reply to an email. Body: same shape as `/send` plus `in_reply_to` and `thread_id` are auto-populated.

---

## Sync — `/api/v1/sync`

### Gmail

| Method | Path | Description |
|--------|------|-------------|
| POST | `/sync/start` | Start Gmail sync — incremental if `historyId` exists, full otherwise |
| POST | `/sync/incremental` | Force Gmail incremental sync |
| POST | `/sync/force` | Force Gmail full re-sync (discards existing historyId) |
| GET | `/sync/status` | Get status of the latest Gmail sync job |

### Outlook

| Method | Path | Description |
|--------|------|-------------|
| POST | `/sync/outlook/start` | Start Outlook sync — incremental if deltaToken exists, full otherwise |
| POST | `/sync/outlook/force` | Force Outlook full re-sync |
| GET | `/sync/outlook/status` | Get status of the latest Outlook sync job |

### Sync job response

```json
{
  "job": {
    "id": "uuid",
    "sync_type": "incremental",
    "status": "running",
    "total_messages": 5000,
    "processed_messages": 1200,
    "progress_pct": 24,
    "started_at": 1700000000000,
    "completed_at": null,
    "error_message": null
  }
}
```

Status values: `pending` → `running` → `completed` | `failed`

---

## Gmail — `/api/v1/gmail`

| Method | Path | Description |
|--------|------|-------------|
| GET | `/gmail/labels` | List all Gmail labels (system + user-created) |

---

## Outlook — `/api/v1/outlook`

| Method | Path | Description |
|--------|------|-------------|
| GET | `/outlook/folders` | List Outlook mail folders |

---

## Rules — `/api/v1/rules`

| Method | Path | Description |
|--------|------|-------------|
| GET | `/rules` | List all automation rules |
| POST | `/rules` | Create a rule |
| GET | `/rules/{rule_id}` | Get a single rule |
| PUT | `/rules/{rule_id}` | Replace a rule (full update) |
| PATCH | `/rules/{rule_id}/enabled` | Toggle rule on/off |
| DELETE | `/rules/{rule_id}` | Delete a rule |
| POST | `/rules/{rule_id}/run` | Run a rule against the inbox immediately |
| POST | `/rules/simulate` | Dry-run — returns emails that would match given conditions |

### Rule object

```json
{
  "id": "uuid",
  "name": "Archive newsletters",
  "description": null,
  "is_enabled": true,
  "match_mode": "all",
  "conditions": [
    { "field": "sender", "operator": "contains", "value": "newsletter" }
  ],
  "actions": [
    { "type": "archive" }
  ],
  "priority": 0,
  "run_count": 12,
  "last_run_at": "2026-08-01T10:00:00Z",
  "created_at": "2026-07-01T00:00:00Z"
}
```

**Condition fields:** `sender`, `domain`, `subject`, `snippet`, `label`
**Condition operators:** `contains`, `not_contains`, `equals`, `not_equals`, `starts_with`, `ends_with`, `matches_regex`
**Rule action types:** `archive`, `unarchive`, `trash`, `mark_read`, `mark_unread`, `star`, `unstar`, `label`, `unlabel`

---

## AI — `/api/v1/ai`

All AI endpoints require Ollama to be running. Returns `503` if Ollama is unavailable.

| Method | Path | Description |
|--------|------|-------------|
| GET | `/ai/status` | Check if Ollama is reachable and which model is loaded |
| POST | `/ai/summarize` | Summarize an email body |
| POST | `/ai/suggest-labels` | Suggest Gmail labels for an email |
| POST | `/ai/draft-reply` | Draft a reply to an email |
| POST | `/ai/improve` | Improve a draft (6 tone options: professional, casual, concise, detailed, formal, friendly) |
| POST | `/ai/search` | Natural-language search — translates a plain-English query into search operators |

### `GET /ai/status` response

```json
{ "available": true, "provider": "ollama", "model": "llama3.2" }
```

### `POST /ai/summarize` request

```json
{ "email_id": "uuid" }
```

### `POST /ai/improve` request

```json
{ "text": "draft text here", "tone": "professional" }
```

---

## Error responses

All errors follow the same shape:

```json
{ "detail": "Human-readable error message" }
```

Common HTTP status codes:

| Code | Meaning |
|------|---------|
| 400 | Bad request (invalid body) |
| 401 | Not authenticated — session expired or missing |
| 403 | Forbidden — resource belongs to another user |
| 404 | Email / rule / account not found |
| 422 | Validation error (e.g., bulk action exceeds 1,000 emails) |
| 503 | Ollama unavailable (AI endpoints only) |
