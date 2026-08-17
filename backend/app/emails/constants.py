"""
Shared constants for email label/action mapping.

These maps are used by both EmailService (bulk actions) and RuleService
(rule execution) so they live in a shared module rather than being private
to either service.
"""

from __future__ import annotations

# Maps each BulkAction to (add_label_ids, remove_label_ids) for Gmail batchModify.
GMAIL_LABEL_MAP: dict[str, tuple[list[str], list[str]]] = {
    "archive": ([], ["INBOX"]),
    "unarchive": (["INBOX"], ["TRASH"]),  # also clears TRASH so restore-from-trash works
    "trash": (["TRASH"], ["INBOX"]),
    "restore_trash": (["INBOX"], ["TRASH"]),  # move from Trash back to Inbox
    "mark_read": ([], ["UNREAD"]),
    "mark_unread": (["UNREAD"], []),
    "star": (["STARRED"], []),
    "unstar": ([], ["STARRED"]),
    "spam": (["SPAM"], ["INBOX"]),
    "not_spam": (["INBOX"], ["SPAM"]),
    # "delete" is handled separately (permanent delete — removes DB row)
}

# Maps each BulkAction to the DB field update dict for the Email table.
DB_FIELD_MAP: dict[str, dict] = {
    "archive": {"is_inbox": False},
    "unarchive": {"is_inbox": True},
    "trash": {"is_inbox": False},
    "restore_trash": {"is_inbox": True},
    "mark_read": {"is_read": True},
    "mark_unread": {"is_read": False},
    "star": {"is_starred": True},
    "unstar": {"is_starred": False},
    "spam": {"is_inbox": False},
    "not_spam": {"is_inbox": True},
}
