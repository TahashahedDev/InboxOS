# Gmail History API

## In simple words

Instead of re-downloading every email to check what changed, InboxOS asks
Gmail "what happened since checkpoint X?" and gets back a short list of
changes. That list is the History API.

## Why InboxOS uses it

A full re-sync of a 20,000-message inbox costs roughly 100,000 quota units
(`5 units × 20,000 messages`) and takes minutes. Checking for changes with
the History API costs 2 units per call and takes milliseconds — because
Gmail is doing the diffing, not InboxOS.

## How it works here

*Verified in code (`backend/app/providers/gmail/provider.py`, `backend/app/sync/service.py`).*

1. After a full sync, InboxOS stores the account's current `historyId`
   (from `users.getProfile`).
2. On each incremental sync, it calls
   `GET users/me/history?startHistoryId=<id>&historyTypes=messageAdded,messageDeleted,labelAdded,labelRemoved`.
3. Gmail returns a page of history records, each describing one event:
   a message was added, deleted, or had labels added/removed.
4. InboxOS classifies each event:
   - **Added** → fetch metadata, upsert into PostgreSQL.
   - **Deleted** → delete the row from PostgreSQL.
   - **Label changed** → re-fetch the message directly (see "why re-fetch"
     below), but only if the row still exists in InboxOS's database.
5. The latest `historyId` from the response is stored for the next
   incremental sync.

**Why re-fetch instead of applying the delta directly?** The History API
reports *relative* changes ("UNREAD was removed"), not the message's full
label state. To know the current label set, InboxOS would need to already
have a correct baseline — which defeats the point. Re-fetching the message
gives Gmail's authoritative current state directly, at the cost of one extra
API call per changed message.

**Checkpoint expiry:** Gmail discards history older than roughly 30 days. A
`404` from `history.list` means the checkpoint expired — InboxOS catches this
and falls back to a full sync automatically (verified: `ValueError` raised in
`get_history`, caught in `_run_incremental_sync`, calls `_run_full_sync`).

## Example

A user archives 3 emails from their phone's Gmail app. On InboxOS's next
incremental sync, the History API reports 3 `labelsRemoved` events (INBOX
removed). InboxOS re-fetches those 3 messages, sees `is_inbox=False`, and
updates PostgreSQL — without touching the other 19,997 messages.

## Interview question

**What happens if two label changes for the same message arrive in different
history pages?**

## Short answer

InboxOS accumulates all `labelsAdded`/`labelsRemoved` events across every
page into a per-message set before acting, then re-fetches each changed
message once at the end — so the final state reflects Gmail's ground truth
regardless of how many intermediate events occurred, avoiding any need to
replay them in order.

## Further reading

- [Gmail API — Synchronizing Clients with the History API](https://developers.google.com/gmail/api/guides/sync)
