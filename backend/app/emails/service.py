from __future__ import annotations

import asyncio
import base64
import math
import uuid
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

import structlog
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import ConnectedAccount
from app.auth.models import GmailAccount
from app.auth.service import auth_service
from app.emails.constants import DB_FIELD_MAP, GMAIL_LABEL_MAP
from app.emails.repository import email_repo
from app.emails.schemas import (
    AttachmentInfo,
    BulkActionResponse,
    EmailBodyResponse,
    EmailListResponse,
    EmailOut,
    EmailStatsResponse,
    SendEmailRequest,
    SendEmailResponse,
    ThreadMessageOut,
    ThreadResponse,
)
from app.providers.gmail.provider import (
    GmailProvider,  # noqa: F401  used via _get_gmail_provider factory
)

logger = structlog.get_logger(__name__)


def _resolve_account_for_email(email, accounts: list) -> ConnectedAccount | None:
    """Return the ConnectedAccount from accounts that owns this email row."""
    for acc in accounts:
        if acc.provider == "gmail" and email.gmail_account_id == acc.id:
            return acc
        if acc.provider == "outlook" and email.outlook_account_id == acc.id:
            return acc
    return None


class EmailService:
    async def list_emails(
        self,
        db: AsyncSession,
        gmail_account_id: uuid.UUID,
        *,
        page: int = 1,
        per_page: int = 50,
        search: str | None = None,
        filter_unread: bool = False,
        filter_starred: bool = False,
        filter_inbox: bool = False,
        filter_important: bool = False,
        filter_label_id: str | None = None,
        filter_category: str | None = None,
        sort_by: str = "newest",
        provider: str = "gmail",
    ) -> EmailListResponse:
        per_page = min(per_page, 100)
        emails, total = await email_repo.list_emails(
            db,
            gmail_account_id,
            page=page,
            per_page=per_page,
            search=search or None,
            is_read=False if filter_unread else None,
            is_starred=True if filter_starred else None,
            is_inbox=True if filter_inbox else None,
            is_important=True if filter_important else None,
            label_id=filter_label_id,
            category=filter_category,
            sort_by=sort_by,
            provider=provider,  # type: ignore[arg-type]
        )
        pages = max(1, math.ceil(total / per_page))
        return EmailListResponse(
            emails=[EmailOut.model_validate(e) for e in emails],
            total=total,
            page=page,
            per_page=per_page,
            pages=pages,
        )

    async def get_email(
        self,
        db: AsyncSession,
        email_id: uuid.UUID,
        gmail_account_id: uuid.UUID,
        provider: str = "gmail",
    ) -> EmailOut | None:
        email = await email_repo.get_by_id(db, email_id, gmail_account_id, provider=provider)  # type: ignore[arg-type]
        if email is None:
            return None
        return EmailOut.model_validate(email)

    async def get_stats(
        self,
        db: AsyncSession,
        gmail_account_id: uuid.UUID,
        provider: str = "gmail",
    ) -> EmailStatsResponse:
        return await email_repo.get_stats(db, gmail_account_id, provider=provider)  # type: ignore[arg-type]

    async def list_emails_multi(
        self,
        db: AsyncSession,
        accounts: list,
        *,
        page: int = 1,
        per_page: int = 50,
        search: str | None = None,
        filter_unread: bool = False,
        filter_starred: bool = False,
        filter_inbox: bool = False,
        filter_important: bool = False,
        filter_label_id: str | None = None,
        filter_category: str | None = None,
        sort_by: str = "newest",
    ) -> EmailListResponse:
        import math

        per_page = min(per_page, 100)
        emails, total = await email_repo.list_emails_multi(
            db,
            accounts,
            page=page,
            per_page=per_page,
            search=search or None,
            is_read=False if filter_unread else None,
            is_starred=True if filter_starred else None,
            is_inbox=True if filter_inbox else None,
            is_important=True if filter_important else None,
            label_id=filter_label_id,
            category=filter_category,
            sort_by=sort_by,
        )
        pages = max(1, math.ceil(total / per_page))
        return EmailListResponse(
            emails=[EmailOut.model_validate(e) for e in emails],
            total=total,
            page=page,
            per_page=per_page,
            pages=pages,
        )

    async def get_stats_multi(
        self,
        db: AsyncSession,
        accounts: list,
    ) -> EmailStatsResponse:
        return await email_repo.get_stats_multi(db, accounts)

    async def get_email_any(
        self,
        db: AsyncSession,
        email_id: uuid.UUID,
        accounts: list,
    ) -> tuple[EmailOut, ConnectedAccount] | None:
        email = await email_repo.get_by_id_any(db, email_id, accounts)
        if email is None:
            return None
        account = _resolve_account_for_email(email, accounts)
        if account is None:
            return None
        return EmailOut.model_validate(email), account

    async def bulk_action_multi(
        self,
        db: AsyncSession,
        accounts: list,
        email_ids: list[str],
        action: str,
        label_id: str | None = None,
    ) -> BulkActionResponse:
        parsed_ids = [uuid.UUID(eid) for eid in email_ids]
        emails = await email_repo.get_by_ids_any(db, parsed_ids, accounts)

        # Group emails by their owning account
        groups: dict[uuid.UUID, tuple[ConnectedAccount, list[uuid.UUID]]] = {}
        for email in emails:
            acc = _resolve_account_for_email(email, accounts)
            if acc is None:
                continue
            if acc.id not in groups:
                groups[acc.id] = (acc, [])
            groups[acc.id][1].append(email.id)

        total_affected = 0
        total_failed = 0
        for acc, group_ids in groups.values():
            result = await self.bulk_action(
                db, acc, [str(gid) for gid in group_ids], action, label_id
            )
            total_affected += result.affected
            total_failed += result.failed

        return BulkActionResponse(affected=total_affected, action=action, failed=total_failed)

    async def send_email_from_context(
        self,
        db: AsyncSession,
        accounts: list,
        req: SendEmailRequest,
        account_id: uuid.UUID | None = None,
    ) -> SendEmailResponse:
        target: ConnectedAccount | None = None
        if account_id is not None:
            for acc in accounts:
                if acc.id == account_id:
                    target = acc
                    break
        if target is None:
            target = accounts[0]
        return await self.send_email(db, target, req)

    def _get_gmail_provider(self, credentials) -> GmailProvider:
        return GmailProvider(credentials)

    async def bulk_action(
        self,
        db: AsyncSession,
        account: GmailAccount | ConnectedAccount,
        email_ids: list[str],
        action: str,
        label_id: str | None = None,
    ) -> BulkActionResponse:
        if isinstance(account, ConnectedAccount):
            provider = account.provider
            account_id = account.id
        else:
            provider = "gmail"
            account_id = account.id

        parsed_ids = [uuid.UUID(eid) for eid in email_ids]

        # Fetch (uuid, provider_message_id) pairs so we can do partial-failure DB updates.
        pairs = await email_repo.get_gmail_id_uuid_pairs(
            db,
            parsed_ids,
            account_id,
            provider=provider,  # type: ignore[arg-type]
        )
        mid_to_uuid: dict[str, uuid.UUID] = {mid: uid for uid, mid in pairs}
        provider_msg_ids = list(mid_to_uuid.keys())

        # IDs that succeed at the provider level (starts as all, narrowed on partial failure).
        succeeded_ids = parsed_ids
        failed_count = 0

        if provider_msg_ids:
            if provider == "outlook":
                from app.auth.outlook_service import outlook_auth_service
                from app.providers.outlook.provider import OutlookProvider

                outlook_account = (
                    account.outlook_account if isinstance(account, ConnectedAccount) else None
                )
                if outlook_account is None:
                    raise ValueError("No Outlook account on ConnectedAccount")

                access_token = await outlook_auth_service.get_valid_access_token(
                    db, outlook_account
                )
                outlook_provider = OutlookProvider(
                    access_token,
                    inbox_folder_id=outlook_account.inbox_folder_id,
                )

                if action == "delete":
                    results = await asyncio.gather(
                        *[outlook_provider.delete(mid) for mid in provider_msg_ids],
                        return_exceptions=True,
                    )
                    failed_mids = {
                        mid
                        for mid, r in zip(provider_msg_ids, results, strict=True)
                        if isinstance(r, Exception)
                    }
                    if failed_mids:
                        if len(failed_mids) == len(provider_msg_ids):
                            logger.error(
                                "emails.bulk_action.outlook_all_failed",
                                action=action,
                                count=len(failed_mids),
                            )
                            raise RuntimeError(
                                f"All {len(failed_mids)} Outlook delete calls failed"
                            )
                        logger.warning(
                            "emails.bulk_action.outlook_partial_failure",
                            action=action,
                            succeeded=len(provider_msg_ids) - len(failed_mids),
                            failed=len(failed_mids),
                        )
                        failed_count = len(failed_mids)
                        succeeded_ids = [
                            mid_to_uuid[mid] for mid in provider_msg_ids if mid not in failed_mids
                        ]
                elif action in ("apply_label", "remove_label") and label_id:
                    add = [label_id] if action == "apply_label" else []
                    remove = [label_id] if action == "remove_label" else []
                    try:
                        await outlook_provider.batch_modify_labels(provider_msg_ids, add, remove)
                    except Exception as exc:
                        logger.error(
                            "emails.bulk_action.outlook_failed",
                            action=action,
                            error=str(exc),
                        )
                        raise
                else:
                    label_change = GMAIL_LABEL_MAP.get(action)
                    if label_change is not None:
                        add_labels, remove_labels = label_change
                        try:
                            await outlook_provider.batch_modify_labels(
                                provider_msg_ids, add_labels, remove_labels
                            )
                        except Exception as exc:
                            logger.error(
                                "emails.bulk_action.outlook_failed",
                                action=action,
                                error=str(exc),
                            )
                            raise
            else:
                # Gmail path
                gmail_account = (
                    account.gmail_account if isinstance(account, ConnectedAccount) else account
                )
                credentials = await auth_service.get_valid_credentials(db, gmail_account)
                gmail_provider = self._get_gmail_provider(credentials)

                if action in ("delete", "trash"):
                    # Use batchModify (single HTTP call) to add TRASH / remove INBOX.
                    # batchModify is thread-safe and generates correct history events
                    # for incremental sync.
                    try:
                        await gmail_provider.batch_modify_labels(
                            provider_msg_ids, ["TRASH"], ["INBOX"]
                        )
                    except Exception as exc:
                        logger.error(
                            "emails.bulk_action.gmail_failed",
                            action=action,
                            error=str(exc),
                            count=len(provider_msg_ids),
                        )
                        raise
                elif action in ("apply_label", "remove_label") and label_id:
                    add = [label_id] if action == "apply_label" else []
                    remove = [label_id] if action == "remove_label" else []
                    try:
                        await gmail_provider.batch_modify_labels(provider_msg_ids, add, remove)
                    except Exception as exc:
                        logger.error(
                            "emails.bulk_action.gmail_failed",
                            action=action,
                            error=str(exc),
                        )
                        raise
                else:
                    label_change = GMAIL_LABEL_MAP.get(action)
                    if label_change is not None:
                        add_labels, remove_labels = label_change
                        try:
                            await gmail_provider.batch_modify_labels(
                                provider_msg_ids, add_labels, remove_labels
                            )
                        except Exception as exc:
                            logger.error(
                                "emails.bulk_action.gmail_failed",
                                action=action,
                                error=str(exc),
                            )
                            raise

        # Mirror change in PostgreSQL — only for emails that succeeded at the provider level.
        if action == "delete":
            # For Gmail: gmail.modify scope cannot permanently delete from Gmail, but we
            # delete the row from InboxOS DB. The email stays in Gmail Trash, but
            # incremental sync's label-changes path uses get_existing_in_set and skips
            # IDs that are no longer in the DB — so the email never reappears in InboxOS.
            # For Outlook: message is permanently deleted at the provider — remove from DB.
            affected = await email_repo.delete_batch(
                db,
                succeeded_ids,
                account_id,
                provider=provider,  # type: ignore[arg-type]
            )
        elif action == "trash":
            affected = await email_repo.bulk_update_labels(
                db,
                succeeded_ids,
                account_id,
                flag_updates={"is_inbox": False},
                add_labels=["TRASH"],
                remove_labels=["INBOX"],
                provider=provider,  # type: ignore[arg-type]
            )
        elif action in ("apply_label", "remove_label") and label_id:
            add = [label_id] if action == "apply_label" else []
            remove = [label_id] if action == "remove_label" else []
            affected = await email_repo.bulk_update_labels(
                db,
                succeeded_ids,
                account_id,
                flag_updates={},
                add_labels=add,
                remove_labels=remove,
                provider=provider,  # type: ignore[arg-type]
            )
        else:
            flag_updates = DB_FIELD_MAP.get(action, {})
            label_change = GMAIL_LABEL_MAP.get(action)
            if label_change is not None or flag_updates:
                add_labels, remove_labels = label_change if label_change else ([], [])
                affected = await email_repo.bulk_update_labels(
                    db,
                    succeeded_ids,
                    account_id,
                    flag_updates=flag_updates,
                    add_labels=add_labels,
                    remove_labels=remove_labels,
                    provider=provider,  # type: ignore[arg-type]
                )
            else:
                affected = len(succeeded_ids)

        return BulkActionResponse(affected=affected, action=action, failed=failed_count)

    async def get_email_body(
        self,
        db: AsyncSession,
        email_id: uuid.UUID,
        account: GmailAccount | ConnectedAccount,
    ) -> EmailBodyResponse | None:
        if isinstance(account, ConnectedAccount):
            provider = account.provider
            account_id = account.id
        else:
            provider = "gmail"
            account_id = account.id

        email = await email_repo.get_by_id(db, email_id, account_id, provider=provider)  # type: ignore[arg-type]
        if email is None:
            return None

        if provider == "outlook":
            from app.auth.outlook_service import outlook_auth_service
            from app.providers.outlook.provider import OutlookProvider

            outlook_account = (
                account.outlook_account if isinstance(account, ConnectedAccount) else None
            )
            if outlook_account is None:
                raise ValueError("No Outlook account on ConnectedAccount")

            access_token = await outlook_auth_service.get_valid_access_token(db, outlook_account)
            outlook_provider = OutlookProvider(
                access_token,
                inbox_folder_id=outlook_account.inbox_folder_id,
            )
            msg = await outlook_provider.get_message_full(email.gmail_message_id)
            return _parse_outlook_full_message(email, msg)

        # Gmail
        gmail_account = account.gmail_account if isinstance(account, ConnectedAccount) else account
        credentials = await auth_service.get_valid_credentials(db, gmail_account)
        gmail_provider = self._get_gmail_provider(credentials)
        msg = await gmail_provider.get_message_full(email.gmail_message_id)
        return _parse_full_message(email, msg)

    async def get_thread(
        self,
        db: AsyncSession,
        email_id: uuid.UUID,
        account: GmailAccount | ConnectedAccount,
    ) -> ThreadResponse | None:
        if isinstance(account, ConnectedAccount):
            provider = account.provider
            account_id = account.id
        else:
            provider = "gmail"
            account_id = account.id

        email = await email_repo.get_by_id(db, email_id, account_id, provider=provider)  # type: ignore[arg-type]
        if email is None:
            return None

        if provider == "outlook":
            from app.auth.outlook_service import outlook_auth_service
            from app.providers.outlook.provider import OutlookProvider

            outlook_account = (
                account.outlook_account if isinstance(account, ConnectedAccount) else None
            )
            if outlook_account is None:
                raise ValueError("No Outlook account on ConnectedAccount")

            access_token = await outlook_auth_service.get_valid_access_token(db, outlook_account)
            outlook_provider = OutlookProvider(
                access_token,
                inbox_folder_id=outlook_account.inbox_folder_id,
            )
            msgs = await outlook_provider.get_conversation(email.thread_id)

            messages = [_parse_outlook_thread_message(m) for m in msgs]
            return ThreadResponse(thread_id=email.thread_id, messages=messages)

        # Gmail
        gmail_account = account.gmail_account if isinstance(account, ConnectedAccount) else account
        credentials = await auth_service.get_valid_credentials(db, gmail_account)
        gmail_provider = self._get_gmail_provider(credentials)
        thread_data = await gmail_provider.get_thread(email.thread_id)

        messages = [_parse_thread_message(msg) for msg in thread_data.get("messages", [])]
        return ThreadResponse(thread_id=email.thread_id, messages=messages)

    async def send_email(
        self,
        db: AsyncSession,
        account: GmailAccount | ConnectedAccount,
        req: SendEmailRequest,
    ) -> SendEmailResponse:
        provider = account.provider if isinstance(account, ConnectedAccount) else "gmail"

        if provider == "outlook":
            from app.auth.outlook_service import outlook_auth_service
            from app.providers.outlook.provider import OutlookProvider

            outlook_account = (
                account.outlook_account if isinstance(account, ConnectedAccount) else None
            )
            if outlook_account is None:
                raise ValueError("No Outlook account on ConnectedAccount")

            access_token = await outlook_auth_service.get_valid_access_token(db, outlook_account)
            outlook_provider = OutlookProvider(access_token)

            graph_message = _build_graph_message(
                sender=outlook_account.email,
                to=req.to,
                subject=req.subject,
                body=req.body,
                cc=req.cc,
                bcc=req.bcc,
            )
            await outlook_provider.send_message(graph_message)
            return SendEmailResponse(id="", thread_id=req.thread_id or "", label_ids=[])

        # Gmail
        gmail_account = account.gmail_account if isinstance(account, ConnectedAccount) else account
        credentials = await auth_service.get_valid_credentials(db, gmail_account)
        gmail_provider = self._get_gmail_provider(credentials)

        raw = _build_raw_email(
            sender=gmail_account.email,
            to=req.to,
            subject=req.subject,
            body=req.body,
            cc=req.cc,
            bcc=req.bcc,
            in_reply_to=req.in_reply_to,
        )
        result = await gmail_provider.send_message(raw, thread_id=req.thread_id)
        return SendEmailResponse(
            id=result["id"],
            thread_id=result["threadId"],
            label_ids=result.get("labelIds", []),
        )


def _get_header(headers: list[dict], name: str) -> str | None:
    name_lower = name.lower()
    for h in headers:
        if h.get("name", "").lower() == name_lower:
            return h.get("value")
    return None


def _decode_body_part(part: dict) -> str | None:
    data = part.get("body", {}).get("data")
    if not data:
        return None
    try:
        return base64.urlsafe_b64decode(data + "==").decode("utf-8", errors="replace")
    except Exception:
        return None


def _extract_parts(
    payload: dict,
    html_parts: list[str],
    text_parts: list[str],
    attachments: list[AttachmentInfo],
    inline_images: dict[str, tuple[str, str]] | None = None,
) -> None:
    """Recursively walk Gmail message payload parts to extract HTML, text, and attachments."""
    mime = payload.get("mimeType", "")
    parts = payload.get("parts", [])

    if parts:
        for part in parts:
            _extract_parts(part, html_parts, text_parts, attachments, inline_images)
    else:
        filename = payload.get("filename", "")
        body = payload.get("body", {})
        attachment_id = body.get("attachmentId")
        headers = payload.get("headers", [])

        # Detect inline images: MIME parts with a Content-ID header and an attachment body.
        # These are referenced in the HTML as cid:<id> and must be proxied.
        content_id_raw = _get_header(headers, "Content-ID")
        content_id = content_id_raw.strip("<>") if content_id_raw else None
        disposition = (_get_header(headers, "Content-Disposition") or "").lower()
        is_inline_image = (
            attachment_id is not None
            and content_id is not None
            and "attachment" not in disposition
            and mime.startswith("image/")
        )

        if is_inline_image and inline_images is not None:
            # Store (attachment_id, mime_type) so the proxy returns the right Content-Type.
            inline_images[content_id] = (attachment_id, mime)  # type: ignore[index]
        elif attachment_id and filename:
            attachments.append(
                AttachmentInfo(
                    id=attachment_id,
                    name=filename,
                    mime_type=mime,
                    size=body.get("size", 0),
                )
            )
        elif mime == "text/html":
            decoded = _decode_body_part(payload)
            if decoded:
                html_parts.append(decoded)
        elif mime == "text/plain":
            decoded = _decode_body_part(payload)
            if decoded:
                text_parts.append(decoded)


def _parse_full_message(email, msg: dict) -> EmailBodyResponse:
    from email.utils import parseaddr

    payload = msg.get("payload", {})
    headers = payload.get("headers", [])

    to_header = _get_header(headers, "To") or ""
    to = [r.strip() for r in to_header.split(",") if r.strip()]
    cc_header = _get_header(headers, "Cc") or ""
    cc = [r.strip() for r in cc_header.split(",") if r.strip()]

    from_header = _get_header(headers, "From") or ""
    sender_name_raw, sender_email_raw = parseaddr(from_header)

    html_parts: list[str] = []
    text_parts: list[str] = []
    attachments: list[AttachmentInfo] = []
    inline_images: dict[str, tuple[str, str]] = {}
    _extract_parts(payload, html_parts, text_parts, attachments, inline_images)

    # For simple non-multipart messages the body is directly in payload
    if not html_parts and not text_parts:
        mime = payload.get("mimeType", "")
        decoded = _decode_body_part(payload)
        if decoded:
            if mime == "text/html":
                html_parts.append(decoded)
            else:
                text_parts.append(decoded)

    body_html: str | None = "\n".join(html_parts) or None
    # Replace cid: references with API proxy URLs so the iframe can load inline images.
    if body_html and inline_images:
        from urllib.parse import quote

        for cid, (att_id, mime_type) in inline_images.items():
            proxy = (
                f"/api/v1/emails/{email.id}/attachment/{att_id}"
                f"?gmail_message_id={quote(email.gmail_message_id)}"
                f"&mime_type={quote(mime_type)}"
            )
            body_html = body_html.replace(f"cid:{cid}", proxy)

    return EmailBodyResponse(
        id=str(email.id),
        gmail_message_id=email.gmail_message_id,
        thread_id=email.thread_id,
        subject=email.subject,
        sender_name=sender_name_raw or email.sender_name,
        sender_email=sender_email_raw.lower() or email.sender_email,
        reply_to=_get_header(headers, "Reply-To"),
        to=to,
        cc=cc,
        date=email.date,
        label_ids=email.label_ids or [],
        snippet=email.snippet or "",
        body_html=body_html,
        body_text="\n".join(text_parts) or None,
        attachments=attachments,
        is_read=email.is_read,
        is_starred=email.is_starred,
        is_inbox=email.is_inbox,
        is_important=email.is_important,
        message_id_header=_get_header(headers, "Message-ID"),
    )


def _parse_outlook_full_message(email, msg: dict) -> EmailBodyResponse:

    sender_raw = msg.get("sender", {}).get("emailAddress", {})
    sender_name = sender_raw.get("name") or email.sender_name
    sender_email = (sender_raw.get("address") or email.sender_email or "").lower()

    to = [r.get("emailAddress", {}).get("address", "") for r in msg.get("toRecipients", [])]
    cc = [r.get("emailAddress", {}).get("address", "") for r in msg.get("ccRecipients", [])]
    reply_to_list = msg.get("replyTo", [])
    reply_to = reply_to_list[0].get("emailAddress", {}).get("address") if reply_to_list else None

    body_obj = msg.get("body", {})
    body_content = body_obj.get("content", "")
    content_type = body_obj.get("contentType", "text").lower()

    body_html: str | None = body_content if content_type == "html" else None
    body_text: str | None = body_content if content_type == "text" else None

    attachments = []
    # Outlook inline images have isInline=True and contentBytes; replace their cid: references.
    cid_replacements: dict[str, str] = {}
    for att in msg.get("attachments", []):
        if att.get("@odata.type") != "#microsoft.graph.fileAttachment":
            continue
        att_id = att.get("id", "")
        is_inline = att.get("isInline", False)
        content_id = (att.get("contentId") or "").strip("<>")
        mime_type = att.get("contentType", "application/octet-stream")
        if is_inline and content_id:
            cid_replacements[content_id] = (
                f"/api/v1/emails/{email.id}/attachment/{att_id}?mime_type={mime_type}"
            )
        else:
            attachments.append(
                AttachmentInfo(
                    id=att_id,
                    name=att.get("name", ""),
                    mime_type=mime_type,
                    size=att.get("size", 0),
                )
            )

    if body_html and cid_replacements:
        for cid, proxy_url in cid_replacements.items():
            body_html = body_html.replace(f"cid:{cid}", proxy_url)

    return EmailBodyResponse(
        id=str(email.id),
        gmail_message_id=email.gmail_message_id,
        thread_id=email.thread_id,
        subject=email.subject,
        sender_name=sender_name,
        sender_email=sender_email,
        reply_to=reply_to,
        to=to,
        cc=cc,
        date=email.date,
        label_ids=email.label_ids or [],
        snippet=email.snippet or "",
        body_html=body_html,
        body_text=body_text,
        attachments=attachments,
        is_read=email.is_read,
        is_starred=email.is_starred,
        is_inbox=email.is_inbox,
        is_important=email.is_important,
    )


def _parse_thread_message(msg: dict) -> ThreadMessageOut:
    from email.utils import parseaddr

    payload = msg.get("payload", {})
    headers = payload.get("headers", [])

    from_header = _get_header(headers, "From") or ""
    sender_name_raw, sender_email_raw = parseaddr(from_header)

    internal_date = msg.get("internalDate")
    date_ms = int(internal_date) if internal_date else None

    label_ids = msg.get("labelIds", [])

    html_parts: list[str] = []
    text_parts: list[str] = []
    _extract_parts(payload, html_parts, text_parts, [])

    if not html_parts and not text_parts:
        mime = payload.get("mimeType", "")
        decoded = _decode_body_part(payload)
        if decoded:
            if mime == "text/html":
                html_parts.append(decoded)
            else:
                text_parts.append(decoded)

    return ThreadMessageOut(
        gmail_message_id=msg["id"],
        thread_id=msg.get("threadId", ""),
        subject=_get_header(headers, "Subject"),
        sender_name=sender_name_raw or None,
        sender_email=sender_email_raw.lower() or None,
        date=date_ms,
        snippet=msg.get("snippet", ""),
        body_html="\n".join(html_parts) or None,
        body_text="\n".join(text_parts) or None,
        label_ids=label_ids,
        is_read="UNREAD" not in label_ids,
    )


def _parse_outlook_thread_message(msg: dict) -> ThreadMessageOut:
    sender_raw = msg.get("sender", {}).get("emailAddress", {})
    sender_name = sender_raw.get("name") or None
    sender_email = (sender_raw.get("address") or "").lower() or None

    received = msg.get("receivedDateTime")
    date_ms = None
    if received:
        try:
            from datetime import datetime

            dt = datetime.fromisoformat(received.replace("Z", "+00:00"))
            date_ms = int(dt.timestamp() * 1000)
        except Exception:
            pass

    body_obj = msg.get("body", {})
    body_content = body_obj.get("content", "")
    content_type = body_obj.get("contentType", "text").lower()
    body_html = body_content if content_type == "html" else None
    body_text = body_content if content_type == "text" else None

    label_ids: list[str] = []
    if not msg.get("isRead", True):
        label_ids.append("UNREAD")
    if msg.get("flag", {}).get("flagStatus") == "flagged":
        label_ids.append("STARRED")

    return ThreadMessageOut(
        gmail_message_id=msg.get("id", ""),
        thread_id=msg.get("conversationId", ""),
        subject=msg.get("subject"),
        sender_name=sender_name,
        sender_email=sender_email,
        date=date_ms,
        snippet=msg.get("bodyPreview", ""),
        body_html=body_html,
        body_text=body_text,
        label_ids=label_ids,
        is_read=msg.get("isRead", True),
    )


def _build_raw_email(
    sender: str,
    to: list[str],
    subject: str,
    body: str,
    cc: list[str] | None = None,
    bcc: list[str] | None = None,
    in_reply_to: str | None = None,
) -> str:
    """Build an RFC 2822 email and return it as URL-safe base64."""
    msg = MIMEMultipart("alternative")
    msg["From"] = sender
    msg["To"] = ", ".join(to)
    msg["Subject"] = subject
    if cc:
        msg["Cc"] = ", ".join(cc or [])
    if bcc:
        msg["Bcc"] = ", ".join(bcc or [])
    if in_reply_to:
        msg["In-Reply-To"] = in_reply_to
        msg["References"] = in_reply_to

    msg.attach(MIMEText(body, "plain", "utf-8"))
    raw_bytes = msg.as_bytes()
    return base64.urlsafe_b64encode(raw_bytes).decode("utf-8")


def _build_graph_message(
    sender: str,
    to: list[str],
    subject: str,
    body: str,
    cc: list[str] | None = None,
    bcc: list[str] | None = None,
) -> dict:
    """Build a Microsoft Graph message object for sending."""
    msg: dict = {
        "subject": subject,
        "body": {"contentType": "Text", "content": body},
        "toRecipients": [{"emailAddress": {"address": addr}} for addr in to],
    }
    if cc:
        msg["ccRecipients"] = [{"emailAddress": {"address": addr}} for addr in cc]
    if bcc:
        msg["bccRecipients"] = [{"emailAddress": {"address": addr}} for addr in bcc]
    return msg


email_service = EmailService()
