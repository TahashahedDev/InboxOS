# Microsoft Graph Delta Sync

## In simple words

Microsoft Graph's equivalent of Gmail's History API: instead of a change log
tied to an ID, Graph gives InboxOS an opaque token. Present that token again
and Graph returns only what changed since it was issued.

## Why InboxOS uses it

Same motivation as Gmail's History API: re-listing every message on every
sync would be slow and would burn through Graph's throttling limits.
Delta queries let Microsoft do the diffing server-side.

## How it works here

*Verified in code (`backend/app/providers/outlook/provider.py`, `backend/app/sync/outlook_service.py`).*

1. At the end of a full sync, InboxOS calls
   `GET /me/messages/delta?$top=1` and pages through the response until it
   receives an `@odata.deltaLink` — the `$deltatoken` query parameter is
   extracted from that link and stored on `OutlookAccount.delta_token`.
2. On the next incremental sync: `GET /me/messages/delta?$deltatoken=<token>`.
3. Each item in the response is either a normal message object (added or
   changed) or carries an `@removed` property (deleted).
4. Added/changed messages are upserted; removed messages are deleted from
   PostgreSQL.
5. The response's new `@odata.deltaLink` yields the next delta token, stored
   for the following sync.
6. **Token expiry:** Graph returns HTTP 410 Gone when a delta token has
   expired. InboxOS catches this (`ValueError` raised in `get_history`) and
   falls back to a full sync.

## Example

A user reads an email in Outlook on the web. InboxOS's next delta query
returns that single message with `isRead: true` set — InboxOS updates one
row in PostgreSQL instead of re-listing the whole mailbox.

## Interview question

**How does a delta token differ conceptually from Gmail's historyId?**

## Short answer

A `historyId` is a number the client keeps and passes back — Gmail computes
the diff from that number on every call. A delta token is opaque and
supplied *by* Graph in the previous response (embedded in a full URL,
`@odata.deltaLink`); the client doesn't construct or interpret it, just
stores and replays it. Both serve the identical purpose — a checkpoint for
incremental change detection — with different mechanics and different
expiry signals (404 vs. 410).

## Further reading

- [Microsoft Graph — Use delta query to track changes in mail](https://learn.microsoft.com/en-us/graph/delta-query-messages)
