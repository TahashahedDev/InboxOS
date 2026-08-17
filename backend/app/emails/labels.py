"""
Single source of truth for deriving boolean flag columns from label IDs.

Both Gmail and Outlook normalize their folder/flag state into a list of
label strings (INBOX, UNREAD, STARRED, IMPORTANT, TRASH, SPAM).  This
function is the ONLY place those strings should be translated into the
indexed DB columns — import it everywhere instead of reimplementing.
"""

from __future__ import annotations


def compute_label_flags(label_ids: list[str]) -> dict:
    """
    Return the four boolean flag columns derived from a label-ID list.

    INBOX is False whenever TRASH or SPAM is present because Gmail (and our
    Outlook normalisation) can transiently return both INBOX and TRASH during
    the batchModify propagation window.  Treating TRASH/SPAM as overrides
    prevents sync from restoring trashed or spammed messages to the inbox.
    """
    in_trash = "TRASH" in label_ids
    in_spam = "SPAM" in label_ids
    return {
        "is_read": "UNREAD" not in label_ids,
        "is_starred": "STARRED" in label_ids,
        "is_inbox": "INBOX" in label_ids and not in_trash and not in_spam,
        "is_important": "IMPORTANT" in label_ids,
    }
