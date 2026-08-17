"""
GmailProvider — concrete EmailProvider implementation using google-api-python-client.

All google-api-python-client calls are synchronous. We run them in a thread pool
via asyncio.to_thread() to avoid blocking the event loop.

Quota costs (2026):
  messages.list         5 units
  messages.get (full)  20 units
  messages.get (meta)   5 units  ← always use format=METADATA for initial sync
  messages.batchModify 50 units per call (up to 1000 messages)
  messages.modify       5 units
  messages.trash        5 units
  messages.delete       5 units
  labels.list           1 unit
  history.list          2 units
"""

import asyncio
import socket as _socket
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from functools import partial

import structlog
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError

from app.core.exceptions import (
    MessageNotFoundError,
    QuotaExceededError,
    RateLimitError,
    TokenRevokedError,
)
from app.providers.base import (
    EmailHeader,
    HistoryPage,
    HistoryRecord,
    MessagePage,
    MessageRef,
    ProviderLabel,
)

# httplib2 (used by google-api-python-client) tries DNS addresses sequentially with
# a 60-second socket timeout per attempt. googleapis.com returns IPv6 first, but
# IPv6 TCP connects while the TLS handshake then hangs for the full 60 s — causing
# every Gmail API call to timeout. Prefer IPv4 for googleapis.com so httplib2
# connects on the first attempt instead of waiting out the IPv6 timeout.
_orig_getaddrinfo = _socket.getaddrinfo


def _prefer_ipv4(host, port, family=0, type=0, proto=0, flags=0):
    results = _orig_getaddrinfo(host, port, family, type, proto, flags)
    if isinstance(host, str) and host.endswith(".googleapis.com"):
        return sorted(results, key=lambda r: 0 if r[0] == _socket.AF_INET else 1)
    return results


_socket.getaddrinfo = _prefer_ipv4

logger = structlog.get_logger(__name__)


def _parse_date(date_str: str | None) -> datetime | None:
    if not date_str:
        return None
    try:
        dt = parsedate_to_datetime(date_str)
        return dt.astimezone(UTC) if dt.tzinfo else dt.replace(tzinfo=UTC)
    except Exception:
        return None


def _header_value(headers: list[dict], name: str) -> str | None:
    name_lower = name.lower()
    for h in headers:
        if h.get("name", "").lower() == name_lower:
            return h.get("value")
    return None


def _parse_message_metadata(msg: dict) -> EmailHeader:
    """
    Parse a Gmail API message object (format=METADATA) into EmailHeader.
    Never access msg["payload"]["body"] — body is not fetched in metadata mode.
    """
    headers = msg.get("payload", {}).get("headers", [])
    to_header = _header_value(headers, "To") or ""
    recipients = [r.strip() for r in to_header.split(",") if r.strip()]

    return EmailHeader(
        id=msg["id"],
        thread_id=msg.get("threadId", ""),
        subject=_header_value(headers, "Subject"),
        sender=_header_value(headers, "From"),
        recipients=recipients,
        date=_parse_date(_header_value(headers, "Date")),
        snippet=msg.get("snippet", ""),
        label_ids=msg.get("labelIds", []),
        history_id=msg.get("historyId", ""),
    )


def _handle_http_error(exc: HttpError) -> None:
    status = exc.resp.status
    if status == 401:
        raise TokenRevokedError() from exc
    if status == 429:
        raise RateLimitError() from exc
    if status == 403:
        # Could be quota exceeded or forbidden
        raise QuotaExceededError() from exc
    if status == 404:
        raise MessageNotFoundError("unknown") from exc
    raise exc


class GmailProvider:
    """
    Production implementation of the EmailProvider Protocol.
    Constructed with Google OAuth credentials; call auth_service.get_valid_credentials()
    to obtain fresh credentials before instantiating.
    """

    def __init__(self, credentials: Credentials) -> None:
        # Build the service synchronously — it's lightweight (just sets up the client)
        self._service = build("gmail", "v1", credentials=credentials, cache_discovery=False)

    async def _run(self, func, *args, **kwargs):
        """Execute a synchronous google-api call in the default thread pool."""
        try:
            return await asyncio.to_thread(partial(func, *args, **kwargs))
        except HttpError as exc:
            _handle_http_error(exc)

    # ------------------------------------------------------------------
    # EmailProvider Protocol implementation
    # ------------------------------------------------------------------

    async def list_messages(
        self,
        query: str = "",
        page_token: str | None = None,
        max_results: int = 500,
    ) -> MessagePage:
        """
        List message metadata. Uses format=METADATA to avoid fetching bodies
        (5 units instead of 20 per message).
        """
        kwargs: dict = {
            "userId": "me",
            "maxResults": min(max_results, 500),
            "fields": "messages(id,threadId),nextPageToken,resultSizeEstimate",
        }
        if query:
            kwargs["q"] = query
        if page_token:
            kwargs["pageToken"] = page_token

        result = await self._run(self._service.users().messages().list(**kwargs).execute)
        messages_raw = result.get("messages", [])

        # Fetch metadata for each message in a batch
        headers: list[EmailHeader] = []
        if messages_raw:
            ids = [m["id"] for m in messages_raw]
            headers = await self.get_messages_batch(ids)

        return MessagePage(
            messages=headers,
            next_page_token=result.get("nextPageToken"),
            result_size_estimate=result.get("resultSizeEstimate", 0),
        )

    async def get_messages_batch(self, message_ids: list[str]) -> list[EmailHeader]:
        """
        Fetch message metadata for a list of IDs.
        Uses the Gmail batch API to minimize round-trips.
        Cost: 5 units per message (format=METADATA).
        """
        if not message_ids:
            return []

        # Google's batch API processes up to 100 requests at once.
        # Split into chunks of 100.
        results: list[EmailHeader] = []
        chunk_size = 100

        for i in range(0, len(message_ids), chunk_size):
            chunk = message_ids[i : i + chunk_size]
            chunk_results = await self._fetch_metadata_batch(chunk)
            results.extend(chunk_results)

        return results

    async def _fetch_metadata_batch(self, message_ids: list[str]) -> list[EmailHeader]:
        """Fetch up to 100 messages in a single batch HTTP request."""

        def _execute_batch() -> list[dict]:
            messages = []
            batch = self._service.new_batch_http_request()

            def callback(request_id, response, exception):
                if exception:
                    logger.warning("gmail.batch_message_error", request_id=request_id)
                    return
                if response:
                    messages.append(response)

            for mid in message_ids:
                batch.add(
                    self._service.users()
                    .messages()
                    .get(
                        userId="me",
                        id=mid,
                        format="metadata",
                        metadataHeaders=["From", "To", "Subject", "Date"],
                    ),
                    callback=callback,
                )
            batch.execute()
            return messages

        try:
            raw_messages = await asyncio.to_thread(_execute_batch)
        except HttpError as exc:
            _handle_http_error(exc)
            return []

        return [_parse_message_metadata(m) for m in raw_messages]

    async def modify_labels(
        self,
        message_id: str,
        add_label_ids: list[str],
        remove_label_ids: list[str],
    ) -> None:
        body: dict = {}
        if add_label_ids:
            body["addLabelIds"] = add_label_ids
        if remove_label_ids:
            body["removeLabelIds"] = remove_label_ids
        if not body:
            return

        await self._run(
            self._service.users().messages().modify(userId="me", id=message_id, body=body).execute
        )

    async def batch_modify_labels(
        self,
        message_ids: list[str],
        add_label_ids: list[str],
        remove_label_ids: list[str],
    ) -> None:
        """
        Apply the same label changes to up to 1000 messages in a single API call.
        Cost: 50 quota units regardless of message count (up to 1000).
        """
        if not message_ids:
            return

        chunk_size = 1000
        for i in range(0, len(message_ids), chunk_size):
            chunk = message_ids[i : i + chunk_size]
            body: dict = {"ids": chunk}
            if add_label_ids:
                body["addLabelIds"] = add_label_ids
            if remove_label_ids:
                body["removeLabelIds"] = remove_label_ids
            await self._run(
                self._service.users().messages().batchModify(userId="me", body=body).execute
            )

    async def trash(self, message_id: str) -> None:
        await self._run(self._service.users().messages().trash(userId="me", id=message_id).execute)

    async def delete(self, message_id: str) -> None:
        """
        Permanently delete. Requires https://mail.google.com/ scope.
        This scope is NOT in the default GMAIL_SCOPES — it must be requested
        explicitly with a user-facing warning.
        """
        await self._run(self._service.users().messages().delete(userId="me", id=message_id).execute)

    async def list_labels(self) -> list[ProviderLabel]:
        result = await self._run(self._service.users().labels().list(userId="me").execute)
        labels = []
        for lbl in result.get("labels", []):
            labels.append(
                ProviderLabel(
                    id=lbl["id"],
                    name=lbl["name"],
                    type=lbl.get("type", "user").lower(),
                    color=lbl.get("color"),
                )
            )
        return labels

    async def create_label(
        self,
        name: str,
        background_color: str | None = None,
        text_color: str | None = None,
    ) -> dict:
        body: dict = {
            "name": name,
            "labelListVisibility": "labelShow",
            "messageListVisibility": "show",
        }
        if background_color and text_color:
            body["color"] = {"backgroundColor": background_color, "textColor": text_color}
        return await self._run(
            self._service.users().labels().create(userId="me", body=body).execute
        )

    async def update_label(
        self,
        label_id: str,
        name: str | None = None,
        background_color: str | None = None,
        text_color: str | None = None,
    ) -> dict:
        body: dict = {}
        if name is not None:
            body["name"] = name
        if background_color and text_color:
            body["color"] = {"backgroundColor": background_color, "textColor": text_color}
        if not body:
            return {}
        return await self._run(
            self._service.users().labels().patch(userId="me", id=label_id, body=body).execute
        )

    async def delete_label(self, label_id: str) -> None:
        await self._run(self._service.users().labels().delete(userId="me", id=label_id).execute)

    async def get_history(
        self,
        start_history_id: str,
        page_token: str | None = None,
    ) -> HistoryPage:
        """
        Fetch changes since start_history_id using the Gmail History API.
        Cost: 2 quota units — far cheaper than re-scanning all messages.
        """
        kwargs: dict = {
            "userId": "me",
            "startHistoryId": start_history_id,
            "historyTypes": ["messageAdded", "messageDeleted", "labelAdded", "labelRemoved"],
        }
        if page_token:
            kwargs["pageToken"] = page_token

        try:
            result = await self._run(self._service.users().history().list(**kwargs).execute)
        except HttpError as exc:
            if exc.resp.status == 404:
                # History ID has expired (>30 days old) — raise so caller can fall back to
                # full sync. Do NOT return a sentinel: an empty HistoryPage with the same
                # history_id is indistinguishable from a legitimate "no changes" response.
                logger.warning("gmail.history_expired", start_history_id=start_history_id)
                raise ValueError(
                    "Gmail history has expired (404 from History API) — falling back to full sync"
                ) from exc
            _handle_http_error(exc)

        records: list[HistoryRecord] = []
        for h in result.get("history", []):
            record = HistoryRecord(history_id=h["id"])

            for item in h.get("messagesAdded", []):
                m = item.get("message", {})
                ref = MessageRef(id=m["id"], thread_id=m.get("threadId", ""))
                record.messages_added.append(ref)

            for item in h.get("messagesDeleted", []):
                m = item.get("message", {})
                ref = MessageRef(id=m["id"], thread_id=m.get("threadId", ""))
                record.messages_deleted.append(ref)

            for item in h.get("labelsAdded", []):
                m = item.get("message", {})
                record.labels_added.append((m["id"], item.get("labelIds", [])))

            for item in h.get("labelsRemoved", []):
                m = item.get("message", {})
                record.labels_removed.append((m["id"], item.get("labelIds", [])))

            records.append(record)

        return HistoryPage(
            records=records,
            next_page_token=result.get("nextPageToken"),
            history_id=result.get("historyId", start_history_id),
        )

    # ------------------------------------------------------------------
    # Additional Gmail operations (not in base Protocol — Gmail-specific)
    # ------------------------------------------------------------------

    async def get_message_full(self, message_id: str) -> dict:
        """Fetch a single message with full payload (headers + body parts). Cost: 20 units."""
        return await self._run(
            self._service.users().messages().get(userId="me", id=message_id, format="full").execute
        )

    async def get_attachment(self, message_id: str, attachment_id: str) -> bytes:
        """Fetch attachment data by attachmentId. Returns raw bytes."""
        result = await self._run(
            self._service.users()
            .messages()
            .attachments()
            .get(userId="me", messageId=message_id, id=attachment_id)
            .execute
        )
        import base64

        data = result.get("data", "")
        return base64.urlsafe_b64decode(data + "==")

    async def get_thread(self, thread_id: str) -> dict:
        """Fetch a full thread with all messages and their payloads. Cost: 20 units per message."""
        return await self._run(
            self._service.users().threads().get(userId="me", id=thread_id, format="full").execute
        )

    async def send_message(self, raw_message_b64: str, thread_id: str | None = None) -> dict:
        """Send an RFC 2822 message encoded as URL-safe base64."""
        body: dict = {"raw": raw_message_b64}
        if thread_id:
            body["threadId"] = thread_id
        return await self._run(
            self._service.users().messages().send(userId="me", body=body).execute
        )

    async def get_profile(self) -> dict:
        """Return Gmail account profile (email, message/thread totals, historyId)."""
        return await self._run(self._service.users().getProfile(userId="me").execute)

    async def list_message_ids(
        self,
        query: str = "",
        page_token: str | None = None,
        max_results: int = 500,
        include_spam_trash: bool = False,
    ) -> tuple[list[str], str | None, int]:
        """
        Return raw message IDs without fetching metadata.
        Used by full sync to enumerate all IDs first (for accurate total count),
        then fetch metadata in batches of 100.

        Returns: (ids, next_page_token, result_size_estimate)
        """
        kwargs: dict = {
            "userId": "me",
            "maxResults": min(max_results, 500),
            "fields": "messages(id),nextPageToken,resultSizeEstimate",
        }
        if query:
            kwargs["q"] = query
        if page_token:
            kwargs["pageToken"] = page_token
        if include_spam_trash:
            kwargs["includeSpamTrash"] = True

        result = await self._run(self._service.users().messages().list(**kwargs).execute)
        ids = [m["id"] for m in result.get("messages", [])]
        return ids, result.get("nextPageToken"), result.get("resultSizeEstimate", 0)
