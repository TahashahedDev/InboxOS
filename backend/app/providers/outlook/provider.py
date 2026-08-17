"""
OutlookProvider — EmailProvider implementation using Microsoft Graph API.

All HTTP calls use httpx (native async) — no thread pool needed unlike Gmail.
Token must be obtained before construction via OutlookAuthService.get_valid_access_token().

Microsoft Graph endpoints used:
  GET  /me/messages                      → list messages
  GET  /me/messages/{id}                 → get single message
  GET  /me/messages/delta                → incremental sync (delta queries)
  POST /$batch                           → batch multiple requests (up to 20)
  PATCH /me/messages/{id}               → mark read/flag
  POST /me/messages/{id}/move           → move to folder (archive/trash)
  POST /me/messages/{id}/reply          → create reply draft
  POST /me/messages/{id}/replyAll       → create reply-all draft
  POST /me/messages/{id}/forward        → create forward draft
  POST /me/messages/{id}/send           → send draft
  POST /me/sendMail                     → send new mail
  DELETE /me/messages/{id}              → permanent delete
  GET  /me/mailFolders                  → list folders (equivalent to labels)
  POST /me/mailFolders                  → create folder
  PATCH /me/mailFolders/{id}            → rename folder
  DELETE /me/mailFolders/{id}           → delete folder
"""

from __future__ import annotations

import asyncio
from datetime import datetime
from urllib.parse import parse_qs, urlparse

import httpx
import structlog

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

logger = structlog.get_logger(__name__)

GRAPH_BASE = "https://graph.microsoft.com/v1.0"

# Fields fetched for every message listing — minimizes response size
MESSAGE_SELECT = ",".join(
    [
        "id",
        "subject",
        "sender",
        "toRecipients",
        "ccRecipients",
        "receivedDateTime",
        "isRead",
        "flag",
        "parentFolderId",
        "bodyPreview",
        "conversationId",
        "importance",
        "hasAttachments",
    ]
)

# Fields for full message body fetch
FULL_MESSAGE_SELECT = ",".join(
    [
        "id",
        "subject",
        "sender",
        "from",
        "toRecipients",
        "ccRecipients",
        "replyTo",
        "receivedDateTime",
        "isRead",
        "flag",
        "parentFolderId",
        "bodyPreview",
        "body",
        "conversationId",
        "importance",
        "hasAttachments",
        "attachments",
    ]
)


def _parse_date_ms(date_str: str | None) -> int | None:
    if not date_str:
        return None
    try:
        dt = datetime.fromisoformat(date_str.replace("Z", "+00:00"))
        return int(dt.timestamp() * 1000)
    except Exception:
        return None


def _build_label_ids(msg: dict, inbox_folder_id: str | None = None) -> list[str]:
    """Synthesize label IDs from Outlook message properties."""
    ids: list[str] = []
    parent = msg.get("parentFolderId", "")
    if parent:
        ids.append(parent)
    if not msg.get("isRead", True):
        ids.append("UNREAD")
    if msg.get("flag", {}).get("flagStatus") == "flagged":
        ids.append("STARRED")
    if inbox_folder_id and parent == inbox_folder_id:
        ids.append("INBOX")
    if msg.get("importance") == "high":
        ids.append("IMPORTANT")
    return ids


def _msg_to_header(msg: dict, inbox_folder_id: str | None = None) -> EmailHeader:
    recipients = [r.get("emailAddress", {}).get("address", "") for r in msg.get("toRecipients", [])]
    sender_raw = msg.get("sender", {}).get("emailAddress", {})
    sender_str = sender_raw.get("name", "")
    if sender_raw.get("address"):
        sender_str = (
            f"{sender_raw['name']} <{sender_raw['address']}>"
            if sender_raw.get("name")
            else sender_raw["address"]
        )

    label_ids = _build_label_ids(msg, inbox_folder_id)

    date_str = msg.get("receivedDateTime")
    date_val: datetime | None = None
    if date_str:
        date_val = datetime.fromisoformat(date_str.replace("Z", "+00:00"))

    return EmailHeader(
        id=msg["id"],
        thread_id=msg.get("conversationId", ""),
        subject=msg.get("subject"),
        sender=sender_str or None,
        recipients=recipients,
        date=date_val,
        snippet=msg.get("bodyPreview", ""),
        label_ids=label_ids,
        history_id="",
    )


def _extract_delta_token(delta_link: str) -> str:
    """Extract the $deltatoken value from a deltaLink URL."""
    try:
        parsed = urlparse(delta_link)
        params = parse_qs(parsed.query)
        token = params.get("$deltatoken", [None])[0]
        if token:
            return token
        # Some responses embed the token differently
        return delta_link
    except Exception:
        return delta_link


class OutlookProvider:
    """
    Production implementation of EmailProvider for Microsoft Outlook.
    All methods are native async via httpx — no thread pool needed.
    """

    def __init__(self, access_token: str, inbox_folder_id: str | None = None) -> None:
        self._token = access_token
        self._inbox_folder_id = inbox_folder_id
        self._headers = {
            "Authorization": f"Bearer {access_token}",
            "Content-Type": "application/json",
        }

    def _client(self) -> httpx.AsyncClient:
        return httpx.AsyncClient(
            base_url=GRAPH_BASE,
            headers=self._headers,
            timeout=30,
        )

    def _check_error(self, resp: httpx.Response, message_id: str | None = None) -> None:
        if resp.status_code == 401:
            raise TokenRevokedError()
        if resp.status_code == 429:
            raise RateLimitError()
        if resp.status_code == 403:
            raise QuotaExceededError()
        if resp.status_code == 404:
            raise MessageNotFoundError(message_id or "unknown")
        resp.raise_for_status()

    # ------------------------------------------------------------------
    # EmailProvider Protocol implementation
    # ------------------------------------------------------------------

    async def list_messages(
        self,
        query: str = "",
        page_token: str | None = None,
        max_results: int = 100,
    ) -> MessagePage:
        params: dict = {
            "$select": MESSAGE_SELECT,
            "$top": min(max_results, 100),
            "$orderby": "receivedDateTime desc",
        }
        if query:
            params["$search"] = f'"{query}"'
        if page_token:
            # page_token is the full nextLink URL — must NOT pass params={} or
            # httpx 0.28+ strips the existing percent-encoded query string entirely
            url = page_token
            params = None
        else:
            url = "/me/messages"

        async with self._client() as client:
            resp = await client.get(url, params=params)
            self._check_error(resp)
            data = resp.json()

        messages = [_msg_to_header(m, self._inbox_folder_id) for m in data.get("value", [])]
        next_token = data.get("@odata.nextLink")

        return MessagePage(
            messages=messages,
            next_page_token=next_token,
            result_size_estimate=len(messages),
        )

    async def get_messages_batch(self, message_ids: list[str]) -> list[EmailHeader]:
        """Fetch messages serially to stay within Graph throttle limits for personal accounts."""
        if not message_ids:
            return []

        results: list[EmailHeader] = []
        for mid in message_ids:
            async with self._client() as client:
                resp = await client.get(
                    f"/me/messages/{mid}",
                    params={"$select": MESSAGE_SELECT},
                )
                if resp.status_code == 404:
                    continue
                self._check_error(resp, mid)
                header = _msg_to_header(resp.json(), self._inbox_folder_id)
                results.append(header)

        return results

    async def modify_labels(
        self,
        message_id: str,
        add_label_ids: list[str],
        remove_label_ids: list[str],
    ) -> None:
        """
        Map synthetic label IDs to Graph operations.
        INBOX add/remove → move to inbox/archive folder.
        UNREAD remove → isRead=true. STARRED add/remove → flag.
        """
        body: dict = {}

        # Read status
        if "UNREAD" in remove_label_ids:
            body["isRead"] = True
        if "UNREAD" in add_label_ids:
            body["isRead"] = False

        # Flag / star
        if "STARRED" in add_label_ids:
            body["flag"] = {"flagStatus": "flagged"}
        elif "STARRED" in remove_label_ids:
            body["flag"] = {"flagStatus": "notFlagged"}

        if body:
            async with self._client() as client:
                resp = await client.patch(f"/me/messages/{message_id}", json=body)
                self._check_error(resp, message_id)

        # Folder moves (INBOX add = unarchive, INBOX remove = archive)
        if "INBOX" in add_label_ids:
            await self._move_message(message_id, "inbox")
        elif "INBOX" in remove_label_ids:
            await self._move_message(message_id, "archive")

        # TRASH synthetic label
        if "TRASH" in add_label_ids:
            await self._move_message(message_id, "deleteditems")
        elif "TRASH" in remove_label_ids:
            await self._move_message(message_id, "inbox")

    async def batch_modify_labels(
        self,
        message_ids: list[str],
        add_label_ids: list[str],
        remove_label_ids: list[str],
    ) -> None:
        """Apply the same label changes to multiple messages concurrently."""
        if not message_ids:
            return
        await asyncio.gather(
            *[self.modify_labels(mid, add_label_ids, remove_label_ids) for mid in message_ids]
        )

    async def trash(self, message_id: str) -> None:
        await self._move_message(message_id, "deleteditems")

    async def delete(self, message_id: str) -> None:
        async with self._client() as client:
            resp = await client.delete(f"/me/messages/{message_id}")
            if resp.status_code == 404:
                return
            self._check_error(resp, message_id)

    _SYSTEM_FOLDER_NAMES = {
        "inbox",
        "drafts",
        "sent items",
        "deleted items",
        "junk email",
        "outbox",
        "archive",
        "conversation history",
        "clutter",
    }

    async def list_labels(self) -> list[ProviderLabel]:
        """Return mail folders as ProviderLabel objects.

        wellKnownName is not available for personal accounts, so folder type
        is inferred from the display name instead.
        """
        async with self._client() as client:
            resp = await client.get(
                "/me/mailFolders",
                params={"$select": "id,displayName,totalItemCount", "$top": "100"},
            )
            self._check_error(resp)
            data = resp.json()

        labels = []
        for folder in data.get("value", []):
            display = folder["displayName"]
            label_type = "system" if display.lower() in self._SYSTEM_FOLDER_NAMES else "user"
            labels.append(
                ProviderLabel(
                    id=folder["id"],
                    name=display,
                    type=label_type,
                    color=None,
                )
            )
        return labels

    async def get_history(
        self,
        start_history_id: str,
        page_token: str | None = None,
    ) -> HistoryPage:
        """
        Fetch changes since the last delta token using Graph delta queries.
        start_history_id is the delta token from the previous sync.
        Returns HistoryPage where history_id contains the new delta token.
        """
        if page_token:
            # page_token is the full nextLink URL — must NOT pass params={} or
            # httpx 0.28+ strips the existing percent-encoded query string entirely
            url = page_token
            params = None
        else:
            url = "/me/messages/delta"
            params = {"$select": MESSAGE_SELECT}
            if start_history_id:
                params["$deltatoken"] = start_history_id

        async with self._client() as client:
            resp = await client.get(url, params=params)
            if resp.status_code == 410:
                # Delta token expired — caller should fall back to full sync
                raise ValueError("Outlook delta token has expired — falling back to full sync")
            self._check_error(resp)
            data = resp.json()

        next_link = data.get("@odata.nextLink")
        delta_link = data.get("@odata.deltaLink", "")
        new_delta_token = _extract_delta_token(delta_link) if delta_link else start_history_id

        record = HistoryRecord(history_id=new_delta_token)

        for item in data.get("value", []):
            removed = item.get("@removed")
            msg_id = item.get("id", "")
            conversation_id = item.get("conversationId", "")

            if removed:
                record.messages_deleted.append(MessageRef(id=msg_id, thread_id=conversation_id))
            else:
                record.messages_added.append(MessageRef(id=msg_id, thread_id=conversation_id))

        records = [record] if (record.messages_added or record.messages_deleted) else []

        return HistoryPage(
            records=records,
            next_page_token=next_link,
            history_id=new_delta_token,
        )

    # ------------------------------------------------------------------
    # Outlook-specific operations (beyond base Protocol)
    # ------------------------------------------------------------------

    async def get_message_full(self, message_id: str) -> dict:
        """Fetch full message including body and attachments."""
        async with self._client() as client:
            resp = await client.get(
                f"/me/messages/{message_id}",
                params={"$select": FULL_MESSAGE_SELECT, "$expand": "attachments"},
            )
            self._check_error(resp, message_id)
            return resp.json()

    async def get_attachment(self, message_id: str, attachment_id: str) -> bytes:
        """Fetch inline attachment binary data (base64-encoded contentBytes)."""
        async with self._client() as client:
            resp = await client.get(f"/me/messages/{message_id}/attachments/{attachment_id}")
            self._check_error(resp, message_id)
            data = resp.json().get("contentBytes", "")
            import base64

            return base64.b64decode(data)

    async def get_conversation(self, conversation_id: str) -> list[dict]:
        """Fetch all messages in a conversation (thread)."""
        async with self._client() as client:
            resp = await client.get(
                "/me/messages",
                params={
                    "$filter": f"conversationId eq '{conversation_id}'",
                    "$select": FULL_MESSAGE_SELECT,
                    "$orderby": "receivedDateTime asc",
                    "$top": "50",
                },
            )
            self._check_error(resp)
            return resp.json().get("value", [])

    async def send_message(self, message: dict) -> dict:
        """Send a new email. message is a Graph message object with body/subject/etc."""
        async with self._client() as client:
            resp = await client.post("/me/sendMail", json={"message": message})
            self._check_error(resp)
        return {}

    async def reply(self, message_id: str, reply_body: str) -> None:
        """Reply to a message inline."""
        async with self._client() as client:
            resp = await client.post(
                f"/me/messages/{message_id}/reply",
                json={"comment": reply_body},
            )
            self._check_error(resp, message_id)

    async def reply_all(self, message_id: str, reply_body: str) -> None:
        """Reply-all to a message inline."""
        async with self._client() as client:
            resp = await client.post(
                f"/me/messages/{message_id}/replyAll",
                json={"comment": reply_body},
            )
            self._check_error(resp, message_id)

    async def forward(self, message_id: str, to_recipients: list[str], comment: str = "") -> None:
        """Forward a message to a list of recipients."""
        recipients = [{"emailAddress": {"address": addr}} for addr in to_recipients]
        async with self._client() as client:
            resp = await client.post(
                f"/me/messages/{message_id}/forward",
                json={"toRecipients": recipients, "comment": comment},
            )
            self._check_error(resp, message_id)

    async def get_profile(self) -> dict:
        """Return user profile info."""
        async with self._client() as client:
            resp = await client.get(
                "/me", params={"$select": "id,displayName,mail,userPrincipalName"}
            )
            self._check_error(resp)
            return resp.json()

    async def get_inbox_folder_id(self) -> str:
        """Fetch and return the inbox folder ID."""
        async with self._client() as client:
            resp = await client.get("/me/mailFolders/inbox", params={"$select": "id"})
            self._check_error(resp)
            return resp.json()["id"]

    async def list_message_ids(
        self,
        query: str = "",
        page_token: str | None = None,
        max_results: int = 100,
    ) -> tuple[list[str], str | None, int]:
        """Return raw message IDs without full metadata."""
        if page_token:
            # page_token is the full nextLink URL — must NOT pass params={} or
            # httpx 0.28+ strips the existing percent-encoded query string entirely
            url = page_token
            params = None
        else:
            url = "/me/messages"
            params = {"$select": "id,conversationId", "$top": min(max_results, 100)}

        async with self._client() as client:
            resp = await client.get(url, params=params)
            self._check_error(resp)
            data = resp.json()

        ids = [m["id"] for m in data.get("value", [])]
        next_link = data.get("@odata.nextLink")
        return ids, next_link, len(ids)

    async def get_initial_delta_token(self) -> str:
        """
        Perform a minimal delta query to obtain the initial delta token.
        Called at the end of a full sync to establish the baseline for
        future incremental syncs.
        """
        async with self._client() as client:
            resp = await client.get(
                "/me/messages/delta",
                params={"$select": "id", "$top": "1"},
            )
            self._check_error(resp)
            data = resp.json()

        # Page through to the end to get the deltaLink
        next_link = data.get("@odata.nextLink")
        delta_link = data.get("@odata.deltaLink", "")

        while next_link and not delta_link:
            async with self._client() as client:
                resp = await client.get(next_link)
                self._check_error(resp)
                data = resp.json()
            next_link = data.get("@odata.nextLink")
            delta_link = data.get("@odata.deltaLink", "")

        return _extract_delta_token(delta_link) if delta_link else ""

    # ------------------------------------------------------------------
    # Folder / label management (Outlook-specific)
    # ------------------------------------------------------------------

    async def create_folder(self, name: str) -> dict:
        async with self._client() as client:
            resp = await client.post("/me/mailFolders", json={"displayName": name})
            self._check_error(resp)
            return resp.json()

    async def rename_folder(self, folder_id: str, name: str) -> dict:
        async with self._client() as client:
            resp = await client.patch(f"/me/mailFolders/{folder_id}", json={"displayName": name})
            self._check_error(resp, folder_id)
            return resp.json()

    async def delete_folder(self, folder_id: str) -> None:
        async with self._client() as client:
            resp = await client.delete(f"/me/mailFolders/{folder_id}")
            self._check_error(resp, folder_id)

    async def move_to_folder(self, message_id: str, folder_id: str) -> None:
        await self._move_message(message_id, folder_id)

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    async def _move_message(self, message_id: str, destination_id: str) -> None:
        async with self._client() as client:
            resp = await client.post(
                f"/me/messages/{message_id}/move",
                json={"destinationId": destination_id},
            )
            if resp.status_code == 404:
                return
            self._check_error(resp, message_id)
