# Provider Abstraction

## In simple words

An "abstraction" here means: everything above the provider layer (the
service layer, the API routes, the frontend) talks in one consistent
vocabulary — `EmailHeader`, label strings, `HistoryPage` — regardless of
whether the account behind it is Gmail or Outlook. Only the provider module
itself knows which real API it's calling.

## Why InboxOS uses it

Gmail and Microsoft Graph are structurally different APIs: Gmail has labels,
Graph has folders; Gmail has a `historyId`, Graph has a delta token; Gmail's
client library is synchronous, Graph is called over plain async HTTP. Without
an abstraction, every feature (search, bulk actions, rules, sync) would need
an `if provider == "gmail"` branch, and that branching would multiply with
every new feature. With the abstraction, the branching happens exactly once —
inside the two provider modules — and never again.

## How it works here

*Verified in code (`backend/app/providers/base.py`, `backend/app/providers/gmail/provider.py`, `backend/app/providers/outlook/provider.py`).*

Both `GmailProvider` and `OutlookProvider` implement the same `EmailProvider`
protocol: `list_messages`, `get_messages_batch`, `modify_labels`,
`batch_modify_labels`, `trash`, `delete`, `list_labels`, `get_history`, and a
few others. Each returns the same normalized types (`EmailHeader`,
`MessagePage`, `HistoryPage`, `ProviderLabel`) no matter which provider
produced them.

The normalization happens inside each provider:
- `GmailProvider` parses Gmail's `labelIds` array directly — Gmail already
  speaks in label strings like `INBOX`, `UNREAD`, `STARRED`.
- `OutlookProvider` synthesizes the *same* label vocabulary from Outlook
  concepts that don't naturally use it: `parentFolderId == inbox` becomes
  `INBOX`, `isRead: false` becomes `UNREAD`, a flag becomes `STARRED`
  (`_build_label_ids` in `outlook/provider.py`).

`compute_label_flags()` (`backend/app/emails/labels.py`) then takes that
normalized label list — from either provider — and derives the four boolean
database columns (`is_read`, `is_starred`, `is_inbox`, `is_important`). This
function is the single place that translation happens; nothing else
re-implements it.

## Example

Adding a third provider (say, a generic IMAP account) means writing one new
module that implements the `EmailProvider` protocol and translates IMAP
flags (`\Seen`, `\Flagged`) into the same `INBOX`/`UNREAD`/`STARRED`
vocabulary. The sync engine, the repository, the search parser, and every
frontend component would work unmodified.

## Interview question

**What's the actual cost of this abstraction — what did you have to give up?**

## Short answer

Provider-specific power features are harder to expose. Gmail's advanced
search operators or Graph's `$filter` OData syntax don't map cleanly onto a
lowest-common-denominator interface, so InboxOS's own search operates purely
on the normalized PostgreSQL data rather than delegating to either provider's
native search. That's an accepted trade-off: consistency across providers
mattered more than exposing every provider-specific capability.

## Further reading

- [Python typing — Protocols (structural subtyping)](https://typing.readthedocs.io/en/latest/spec/protocol.html)
