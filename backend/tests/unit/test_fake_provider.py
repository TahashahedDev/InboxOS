"""
Unit tests for FakeEmailProvider.

Covers:
- list_messages, get_messages_batch, modify_labels
- batch_modify_labels, trash, delete, list_labels
- call_count tracking
- quota simulation
- in-memory state consistency
"""

from datetime import UTC, datetime

import pytest

from app.core.exceptions import QuotaExceededError
from app.providers.base import EmailHeader
from app.providers.fake.provider import FakeEmailProvider


def _now() -> datetime:
    return datetime.now(UTC)


@pytest.fixture
def provider() -> FakeEmailProvider:
    p = FakeEmailProvider()
    p.add_message(
        EmailHeader(
            id="msg1",
            thread_id="t1",
            subject="Hello",
            sender="alice@example.com",
            recipients=["bob@example.com"],
            date=_now(),
            snippet="Hello there",
            label_ids=["INBOX", "UNREAD"],
            history_id="h1",
        )
    )
    p.add_message(
        EmailHeader(
            id="msg2",
            thread_id="t2",
            subject="World",
            sender="carol@example.com",
            recipients=["bob@example.com"],
            date=_now(),
            snippet="World news",
            label_ids=["INBOX"],
            history_id="h2",
        )
    )
    return p


class TestListMessages:
    async def test_returns_all_messages(self, provider: FakeEmailProvider):
        page = await provider.list_messages()
        assert len(page.messages) == 2

    async def test_returns_empty_when_no_messages(self):
        p = FakeEmailProvider()
        page = await p.list_messages()
        assert page.messages == []
        assert page.next_page_token is None

    async def test_increments_call_count(self, provider: FakeEmailProvider):
        await provider.list_messages()
        await provider.list_messages()
        assert provider.call_counts["list_messages"] == 2

    async def test_result_size_estimate(self, provider: FakeEmailProvider):
        page = await provider.list_messages()
        assert page.result_size_estimate == 2


class TestGetMessagesBatch:
    async def test_fetches_existing_messages(self, provider: FakeEmailProvider):
        headers = await provider.get_messages_batch(["msg1", "msg2"])
        ids = {h.id for h in headers}
        assert ids == {"msg1", "msg2"}

    async def test_skips_missing_ids(self, provider: FakeEmailProvider):
        headers = await provider.get_messages_batch(["msg1", "nonexistent"])
        assert len(headers) == 1
        assert headers[0].id == "msg1"

    async def test_empty_list_returns_empty(self, provider: FakeEmailProvider):
        headers = await provider.get_messages_batch([])
        assert headers == []

    async def test_increments_call_count(self, provider: FakeEmailProvider):
        await provider.get_messages_batch(["msg1"])
        assert provider.call_counts["get_messages_batch"] == 1


class TestModifyLabels:
    async def test_add_label(self, provider: FakeEmailProvider):
        await provider.modify_labels("msg2", add_label_ids=["STARRED"], remove_label_ids=[])
        msg = provider.get_message("msg2")
        assert msg is not None
        assert "STARRED" in msg.label_ids

    async def test_remove_label(self, provider: FakeEmailProvider):
        await provider.modify_labels("msg1", add_label_ids=[], remove_label_ids=["UNREAD"])
        msg = provider.get_message("msg1")
        assert msg is not None
        assert "UNREAD" not in msg.label_ids

    async def test_add_and_remove_simultaneously(self, provider: FakeEmailProvider):
        await provider.modify_labels("msg1", add_label_ids=["STARRED"], remove_label_ids=["INBOX"])
        msg = provider.get_message("msg1")
        assert msg is not None
        assert "STARRED" in msg.label_ids
        assert "INBOX" not in msg.label_ids

    async def test_noop_on_empty_lists(self, provider: FakeEmailProvider):
        original = provider.get_message("msg1")
        assert original is not None
        original_labels = list(original.label_ids)
        await provider.modify_labels("msg1", add_label_ids=[], remove_label_ids=[])
        msg = provider.get_message("msg1")
        assert msg is not None
        assert msg.label_ids == original_labels


class TestBatchModifyLabels:
    async def test_applies_to_all_ids(self, provider: FakeEmailProvider):
        await provider.batch_modify_labels(
            ["msg1", "msg2"], add_label_ids=["IMPORTANT"], remove_label_ids=[]
        )
        for mid in ["msg1", "msg2"]:
            msg = provider.get_message(mid)
            assert msg is not None
            assert "IMPORTANT" in msg.label_ids

    async def test_empty_ids_changes_nothing(self, provider: FakeEmailProvider):
        before = provider.message_count()
        await provider.batch_modify_labels([], add_label_ids=["X"], remove_label_ids=[])
        assert provider.message_count() == before


class TestTrash:
    async def test_trash_adds_trash_label(self, provider: FakeEmailProvider):
        await provider.trash("msg1")
        msg = provider.get_message("msg1")
        assert msg is not None
        assert "TRASH" in msg.label_ids

    async def test_trash_removes_inbox_label(self, provider: FakeEmailProvider):
        await provider.trash("msg1")
        msg = provider.get_message("msg1")
        assert msg is not None
        assert "INBOX" not in msg.label_ids

    async def test_trash_increments_call_count(self, provider: FakeEmailProvider):
        await provider.trash("msg1")
        assert provider.call_counts["trash"] == 1


class TestDelete:
    async def test_delete_removes_message(self, provider: FakeEmailProvider):
        await provider.delete("msg1")
        assert provider.get_message("msg1") is None
        assert provider.message_count() == 1

    async def test_deleted_id_not_in_batch_results(self, provider: FakeEmailProvider):
        await provider.delete("msg1")
        headers = await provider.get_messages_batch(["msg1"])
        assert headers == []


class TestListLabels:
    async def test_returns_default_labels(self):
        p = FakeEmailProvider()
        labels = await p.list_labels()
        label_ids = {lbl.id for lbl in labels}
        assert "INBOX" in label_ids
        assert "SENT" in label_ids

    async def test_increments_call_count(self):
        p = FakeEmailProvider()
        await p.list_labels()
        assert p.call_counts["list_labels"] == 1


class TestQuotaSimulation:
    async def test_list_messages_raises_on_quota_exceeded(self):
        p = FakeEmailProvider()
        p.simulate_quota_exceeded = True
        with pytest.raises(QuotaExceededError):
            await p.list_messages()

    async def test_get_messages_batch_raises_on_quota_exceeded(self):
        p = FakeEmailProvider()
        p.simulate_quota_exceeded = True
        with pytest.raises(QuotaExceededError):
            await p.get_messages_batch(["anything"])
