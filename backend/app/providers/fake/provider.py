"""
FakeEmailProvider — in-memory EmailProvider for unit tests.

Usage in tests:
    provider = FakeEmailProvider(messages=[...])
    # inject into service under test

Supports:
- Configurable message store
- Label add/remove (modify + batch)
- Trash / delete
- History simulation
- Quota exceeded injection (for testing backoff)
"""

from app.providers.base import (
    EmailHeader,
    HistoryPage,
    MessagePage,
    ProviderLabel,
)

_SYSTEM_LABELS: list[ProviderLabel] = [
    ProviderLabel(id="INBOX", name="INBOX", type="system"),
    ProviderLabel(id="SENT", name="SENT", type="system"),
    ProviderLabel(id="TRASH", name="TRASH", type="system"),
    ProviderLabel(id="SPAM", name="SPAM", type="system"),
    ProviderLabel(id="UNREAD", name="UNREAD", type="system"),
    ProviderLabel(id="STARRED", name="STARRED", type="system"),
    ProviderLabel(id="IMPORTANT", name="IMPORTANT", type="system"),
]


class FakeEmailProvider:
    """
    Satisfies the EmailProvider Protocol without any real network calls.
    All state is held in memory; each test should construct a fresh instance.
    """

    def __init__(
        self,
        messages: list[EmailHeader] | None = None,
        simulate_quota_exceeded: bool = False,
    ) -> None:
        self._messages: dict[str, EmailHeader] = {m.id: m for m in (messages or [])}
        self._deleted: set[str] = set()
        self._labels: list[ProviderLabel] = list(_SYSTEM_LABELS)
        self.simulate_quota_exceeded = simulate_quota_exceeded

        # Call counters — useful for asserting quota efficiency in tests
        self.call_counts: dict[str, int] = {
            "list_messages": 0,
            "get_messages_batch": 0,
            "modify_labels": 0,
            "batch_modify_labels": 0,
            "trash": 0,
            "delete": 0,
            "list_labels": 0,
            "get_history": 0,
        }

    def _check_quota(self) -> None:
        if self.simulate_quota_exceeded:
            from app.core.exceptions import QuotaExceededError

            raise QuotaExceededError()

    def _active(self) -> list[EmailHeader]:
        return [m for mid, m in self._messages.items() if mid not in self._deleted]

    async def list_messages(
        self,
        query: str = "",
        page_token: str | None = None,
        max_results: int = 500,
    ) -> MessagePage:
        self.call_counts["list_messages"] += 1
        self._check_quota()
        msgs = self._active()
        return MessagePage(
            messages=msgs[:max_results],
            next_page_token=None,
            result_size_estimate=len(msgs),
        )

    async def get_messages_batch(self, message_ids: list[str]) -> list[EmailHeader]:
        self.call_counts["get_messages_batch"] += 1
        self._check_quota()
        return [
            self._messages[mid]
            for mid in message_ids
            if mid in self._messages and mid not in self._deleted
        ]

    async def modify_labels(
        self,
        message_id: str,
        add_label_ids: list[str],
        remove_label_ids: list[str],
    ) -> None:
        self.call_counts["modify_labels"] += 1
        self._check_quota()
        if message_id not in self._messages:
            from app.core.exceptions import MessageNotFoundError

            raise MessageNotFoundError(message_id)
        msg = self._messages[message_id]
        current = set(msg.label_ids)
        current.update(add_label_ids)
        current.difference_update(remove_label_ids)
        msg.label_ids = sorted(current)

    async def batch_modify_labels(
        self,
        message_ids: list[str],
        add_label_ids: list[str],
        remove_label_ids: list[str],
    ) -> None:
        self.call_counts["batch_modify_labels"] += 1
        self._check_quota()
        for mid in message_ids:
            await self.modify_labels(mid, add_label_ids, remove_label_ids)

    async def trash(self, message_id: str) -> None:
        self.call_counts["trash"] += 1
        self._check_quota()
        await self.modify_labels(message_id, ["TRASH"], ["INBOX"])

    async def delete(self, message_id: str) -> None:
        self.call_counts["delete"] += 1
        self._check_quota()
        self._deleted.add(message_id)

    async def list_labels(self) -> list[ProviderLabel]:
        self.call_counts["list_labels"] += 1
        self._check_quota()
        return list(self._labels)

    async def get_history(
        self,
        start_history_id: str,
        page_token: str | None = None,
    ) -> HistoryPage:
        self.call_counts["get_history"] += 1
        self._check_quota()
        return HistoryPage(
            records=[],
            next_page_token=None,
            history_id=start_history_id,
        )

    # ------------------------------------------------------------------
    # Test helpers — not part of the EmailProvider protocol
    # ------------------------------------------------------------------

    def add_message(self, message: EmailHeader) -> None:
        self._messages[message.id] = message

    def get_message(self, message_id: str) -> EmailHeader | None:
        if message_id in self._deleted:
            return None
        return self._messages.get(message_id)

    def message_count(self) -> int:
        return len(self._active())
