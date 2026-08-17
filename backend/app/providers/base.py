"""
EmailProvider Protocol — the single abstraction layer between InboxOS
business logic and any email service (Gmail today, Outlook/IMAP later).

All provider-specific logic lives behind this interface. Nothing outside
app/providers/ ever imports from app/providers/gmail/ directly.
"""

from dataclasses import dataclass, field
from datetime import datetime
from typing import Protocol, runtime_checkable


@dataclass
class MessageRef:
    id: str
    thread_id: str


@dataclass
class EmailHeader:
    """
    Metadata fetched via messages.list with format=METADATA.
    Body content is never pre-fetched — only pulled on demand when a
    rule condition requires it (saves 20 quota units per message).
    """

    id: str
    thread_id: str
    subject: str | None
    sender: str | None
    recipients: list[str]
    date: datetime | None
    snippet: str  # 100-char Gmail snippet — never the full body
    label_ids: list[str]
    history_id: str


@dataclass
class MessagePage:
    messages: list[EmailHeader]
    next_page_token: str | None
    result_size_estimate: int


@dataclass
class ProviderLabel:
    id: str
    name: str
    type: str  # "system" | "user"
    color: dict | None = None  # {"backgroundColor": "#...", "textColor": "#..."}


@dataclass
class HistoryRecord:
    history_id: str
    messages_added: list[MessageRef] = field(default_factory=list)
    messages_deleted: list[MessageRef] = field(default_factory=list)
    # (message_id, label_ids_changed)
    labels_added: list[tuple[str, list[str]]] = field(default_factory=list)
    labels_removed: list[tuple[str, list[str]]] = field(default_factory=list)


@dataclass
class HistoryPage:
    records: list[HistoryRecord]
    next_page_token: str | None
    history_id: str  # newest historyId seen — store this for the next incremental sync


@runtime_checkable
class EmailProvider(Protocol):
    """
    Structural protocol — any class that implements these methods satisfies
    the interface without needing to subclass. Use isinstance(x, EmailProvider)
    or just rely on duck typing in production code.
    """

    async def list_messages(
        self,
        query: str = "",
        page_token: str | None = None,
        max_results: int = 500,
    ) -> MessagePage: ...

    async def get_messages_batch(self, message_ids: list[str]) -> list[EmailHeader]: ...

    async def modify_labels(
        self,
        message_id: str,
        add_label_ids: list[str],
        remove_label_ids: list[str],
    ) -> None: ...

    async def batch_modify_labels(
        self,
        message_ids: list[str],
        add_label_ids: list[str],
        remove_label_ids: list[str],
    ) -> None: ...

    async def trash(self, message_id: str) -> None: ...

    async def delete(self, message_id: str) -> None: ...

    async def list_labels(self) -> list[ProviderLabel]: ...

    async def get_history(
        self,
        start_history_id: str,
        page_token: str | None = None,
    ) -> HistoryPage: ...
