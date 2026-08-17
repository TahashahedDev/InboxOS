from __future__ import annotations

import uuid
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import AccountContext
from app.db.session import get_db
from app.emails.schemas import (
    BulkActionRequest,
    BulkActionResponse,
    EmailBodyResponse,
    EmailListResponse,
    EmailOut,
    EmailStatsResponse,
    SendEmailRequest,
    SendEmailResponse,
    ThreadResponse,
)
from app.emails.service import email_service

router = APIRouter(prefix="/emails", tags=["emails"])


@router.get(
    "/stats",
    response_model=EmailStatsResponse,
    summary="Email counts by category",
    description=(
        "Returns total email counts broken down by system and smart categories. "
        "Pass `account_id` to scope to one account; omit for all connected accounts."
    ),
    responses={
        401: {"description": "Not authenticated"},
        403: {"description": "No connected email account"},
    },
)
async def get_email_stats(
    accounts: AccountContext,
    db: AsyncSession = Depends(get_db),
) -> EmailStatsResponse:
    return await email_service.get_stats_multi(db, accounts)


@router.get(
    "/search-suggestions",
    response_model=list[str],
    summary="Search operator autocomplete",
    responses={401: {"description": "Not authenticated"}},
)
async def search_suggestions(
    q: str = Query(default="", max_length=200),
    accounts: AccountContext = ...,
    db: AsyncSession = Depends(get_db),
    limit: int = Query(default=5, ge=1, le=10),
) -> list[str]:
    from sqlalchemy import distinct
    from sqlalchemy import select as sa_select

    from app.emails.models import Email as EmailModel
    from app.emails.repository import _multi_account_cond

    account_cond = _multi_account_cond(accounts)
    if account_cond is None:
        return []

    q_stripped = q.strip()

    if q_stripped.lower().startswith("from:"):
        partial = q_stripped[5:]
        pattern = f"%{partial}%" if partial else "%"
        rows = await db.execute(
            sa_select(distinct(EmailModel.sender_email))
            .where(
                account_cond,
                EmailModel.sender_email.ilike(pattern),
                EmailModel.sender_email.is_not(None),
            )
            .limit(limit)
        )
        return [f"from:{r}" for r in rows.scalars().all() if r]

    if q_stripped.lower().startswith("subject:"):
        partial = q_stripped[8:]
        pattern = f"%{partial}%" if partial else "%"
        rows = await db.execute(
            sa_select(distinct(EmailModel.subject))
            .where(
                account_cond,
                EmailModel.subject.ilike(pattern),
                EmailModel.subject.is_not(None),
            )
            .limit(limit)
        )
        return [f"subject:{(r or '')[:40]}" for r in rows.scalars().all() if r]

    return []


@router.get(
    "",
    response_model=EmailListResponse,
    summary="List emails",
    description=(
        "Returns a paginated list of emails. Pass `account_id` to scope to one account; "
        "omit for all connected accounts (All Accounts view). "
        "Supports full-text search, filtering, and sorting."
    ),
    responses={
        401: {"description": "Not authenticated"},
        403: {"description": "No connected email account"},
    },
)
async def list_emails(
    accounts: AccountContext,
    db: AsyncSession = Depends(get_db),
    page: int = Query(default=1, ge=1),
    per_page: int = Query(default=50, ge=1, le=100),
    search: str | None = Query(default=None),
    unread: bool = Query(default=False),
    starred: bool = Query(default=False),
    inbox: bool = Query(default=False),
    important: bool = Query(default=False),
    label_id: str | None = Query(default=None),
    category: Literal["jobs", "finance", "travel", "newsletters"] | None = Query(default=None),
    sort: Literal["newest", "oldest"] = Query(default="newest"),
) -> EmailListResponse:
    return await email_service.list_emails_multi(
        db,
        accounts,
        page=page,
        per_page=per_page,
        search=search,
        filter_unread=unread,
        filter_starred=starred,
        filter_inbox=inbox,
        filter_important=important,
        filter_label_id=label_id,
        filter_category=category,
        sort_by=sort,
    )


@router.post(
    "/bulk",
    response_model=BulkActionResponse,
    summary="Bulk action on multiple emails",
    description=(
        "Applies an action to up to 500 emails. Works across all connected accounts — "
        "emails are grouped by account and dispatched to the correct provider."
    ),
    responses={
        401: {"description": "Not authenticated"},
        422: {"description": "email_ids is empty or exceeds 500, or action is invalid"},
    },
)
async def bulk_action(
    body: BulkActionRequest,
    accounts: AccountContext,
    db: AsyncSession = Depends(get_db),
) -> BulkActionResponse:
    if not body.email_ids:
        raise HTTPException(status_code=422, detail="email_ids must not be empty.")
    if len(body.email_ids) > 1000:
        raise HTTPException(status_code=422, detail="Cannot act on more than 1000 emails at once.")
    return await email_service.bulk_action_multi(
        db, accounts, body.email_ids, body.action, body.label_id
    )


@router.post(
    "/{email_id}/action",
    response_model=BulkActionResponse,
    summary="Action on a single email",
    responses={
        401: {"description": "Not authenticated"},
        404: {"description": "Email not found"},
    },
)
async def single_email_action(
    email_id: uuid.UUID,
    body: BulkActionRequest,
    accounts: AccountContext,
    db: AsyncSession = Depends(get_db),
) -> BulkActionResponse:
    return await email_service.bulk_action_multi(
        db, accounts, [str(email_id)], body.action, body.label_id
    )


@router.get(
    "/{email_id}",
    response_model=EmailOut,
    summary="Get email metadata",
    responses={
        401: {"description": "Not authenticated"},
        404: {"description": "Email not found"},
    },
)
async def get_email(
    email_id: uuid.UUID,
    accounts: AccountContext,
    db: AsyncSession = Depends(get_db),
) -> EmailOut:
    result = await email_service.get_email_any(db, email_id, accounts)
    if result is None:
        raise HTTPException(status_code=404, detail="Email not found.")
    email_out, _ = result
    return email_out


@router.get(
    "/{email_id}/body",
    response_model=EmailBodyResponse,
    summary="Get full email body",
    description="Fetches the full email body directly from Gmail/Outlook (not cached).",
    responses={
        401: {"description": "Not authenticated"},
        404: {"description": "Email not found"},
        502: {"description": "Provider API error"},
    },
)
async def get_email_body(
    email_id: uuid.UUID,
    accounts: AccountContext,
    db: AsyncSession = Depends(get_db),
) -> EmailBodyResponse:
    result = await email_service.get_email_any(db, email_id, accounts)
    if result is None:
        raise HTTPException(status_code=404, detail="Email not found.")
    _, account = result
    body_result = await email_service.get_email_body(db, email_id, account)
    if body_result is None:
        raise HTTPException(status_code=404, detail="Email not found.")
    return body_result


@router.get(
    "/{email_id}/thread",
    response_model=ThreadResponse,
    summary="Get full email thread",
    responses={
        401: {"description": "Not authenticated"},
        404: {"description": "Email not found"},
        502: {"description": "Provider API error"},
    },
)
async def get_email_thread(
    email_id: uuid.UUID,
    accounts: AccountContext,
    db: AsyncSession = Depends(get_db),
) -> ThreadResponse:
    result = await email_service.get_email_any(db, email_id, accounts)
    if result is None:
        raise HTTPException(status_code=404, detail="Email not found.")
    _, account = result
    thread_result = await email_service.get_thread(db, email_id, account)
    if thread_result is None:
        raise HTTPException(status_code=404, detail="Email not found.")
    return thread_result


@router.get(
    "/{email_id}/attachment/{attachment_id}",
    summary="Proxy inline attachment for CID image rendering",
    responses={
        401: {"description": "Not authenticated"},
        404: {"description": "Email or attachment not found"},
        502: {"description": "Provider API error"},
    },
)
async def get_email_attachment(
    email_id: uuid.UUID,
    attachment_id: str,
    accounts: AccountContext,
    db: AsyncSession = Depends(get_db),
    gmail_message_id: str | None = Query(default=None),
    mime_type: str | None = Query(default=None),
) -> Response:
    result = await email_service.get_email_any(db, email_id, accounts)
    if result is None:
        raise HTTPException(status_code=404, detail="Email not found.")
    email_out, account = result

    provider = account.provider
    msg_id = gmail_message_id or email_out.gmail_message_id

    try:
        if provider == "outlook":
            from app.auth.outlook_service import outlook_auth_service
            from app.providers.outlook.provider import OutlookProvider

            outlook_account = account.outlook_account
            if outlook_account is None:
                raise HTTPException(status_code=404, detail="Account not found.")
            access_token = await outlook_auth_service.get_valid_access_token(db, outlook_account)
            outlook_provider = OutlookProvider(access_token)
            data = await outlook_provider.get_attachment(msg_id, attachment_id)
            return Response(content=data, media_type=mime_type or "application/octet-stream")
        else:
            from app.auth.service import auth_service

            gmail_account = account.gmail_account
            if gmail_account is None:
                raise HTTPException(status_code=404, detail="Account not found.")
            credentials = await auth_service.get_valid_credentials(db, gmail_account)
            gmail_provider = email_service._get_gmail_provider(credentials)
            data = await gmail_provider.get_attachment(msg_id, attachment_id)
            return Response(content=data, media_type=mime_type or "application/octet-stream")
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Provider error: {exc}") from exc


@router.post(
    "/send",
    response_model=SendEmailResponse,
    summary="Send a new email",
    description=(
        "Sends a new email via the connected provider. "
        "Pass `account_id` in the query string to specify which connected account to send from; "
        "omit to use the first connected account."
    ),
    responses={
        401: {"description": "Not authenticated"},
        422: {"description": "Missing required fields"},
        502: {"description": "Provider API error"},
    },
)
async def send_email(
    body: SendEmailRequest,
    accounts: AccountContext,
    db: AsyncSession = Depends(get_db),
) -> SendEmailResponse:
    return await email_service.send_email_from_context(db, accounts, body)


@router.post(
    "/{email_id}/reply",
    response_model=SendEmailResponse,
    summary="Reply to an email",
    responses={
        401: {"description": "Not authenticated"},
        404: {"description": "Original email not found"},
        502: {"description": "Provider API error"},
    },
)
async def reply_to_email(
    email_id: uuid.UUID,
    body: SendEmailRequest,
    accounts: AccountContext,
    db: AsyncSession = Depends(get_db),
) -> SendEmailResponse:
    result = await email_service.get_email_any(db, email_id, accounts)
    if result is None:
        raise HTTPException(status_code=404, detail="Email not found.")
    email_out, account = result

    reply_req = SendEmailRequest(
        to=body.to,
        subject=body.subject,
        body=body.body,
        cc=body.cc,
        bcc=body.bcc,
        in_reply_to=body.in_reply_to,
        thread_id=email_out.thread_id,
    )
    return await email_service.send_email(db, account, reply_req)
