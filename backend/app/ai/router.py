from __future__ import annotations

import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.service import ai_service
from app.auth.dependencies import CurrentGmailAccount
from app.db.session import get_db
from app.emails.repository import email_repo

router = APIRouter(prefix="/ai", tags=["ai"])


class AIStatusResponse(BaseModel):
    available: bool
    provider: str
    model: str | None = None
    base_url: str | None = None


class SummarizeRequest(BaseModel):
    email_id: str


class SummarizeResponse(BaseModel):
    email_id: str
    summary: str


class SuggestLabelsRequest(BaseModel):
    email_id: str


class SuggestLabelsResponse(BaseModel):
    email_id: str
    labels: list[str]


class DraftReplyRequest(BaseModel):
    email_id: str
    body: str = ""  # Email body text; falls back to snippet if omitted


class DraftReplyResponse(BaseModel):
    email_id: str
    draft: str


class ImproveRequest(BaseModel):
    text: str
    tone: str


class ImproveResponse(BaseModel):
    improved: str
    tone: str


class NLSearchRequest(BaseModel):
    query: str


class NLSearchResponse(BaseModel):
    query: str
    translated_query: str
    emails: list[dict]
    total: int


TONE_INSTRUCTIONS: dict[str, str] = {
    "professional": (
        "Make this email more professional and business-appropriate."
        " Elevate the tone while keeping the core message."
    ),
    "friendly": (
        "Make this email warmer and more conversational."
        " Use friendly language while remaining professional."
    ),
    "formal": (
        "Make this email more formal and structured."
        " Use complete sentences and proper business language."
    ),
    "shorter": (
        "Make this email more concise."
        " Remove unnecessary words, keep only the essential information."
    ),
    "expand": (
        "Expand this email with more relevant detail and context"
        " to make it more complete and informative."
    ),
    "grammar": (
        "Fix all grammar, spelling, and punctuation errors."
        " Do not change the meaning, tone, or structure."
    ),
}


@router.get(
    "/status",
    response_model=AIStatusResponse,
    summary="Check AI provider availability",
)
async def ai_status() -> AIStatusResponse:
    """Check if the local Ollama instance is running and reachable."""
    result = await ai_service.check_availability()
    return AIStatusResponse(**result)


@router.post(
    "/summarize",
    response_model=SummarizeResponse,
    summary="Summarize an email using AI",
    responses={
        200: {"description": "AI-generated email summary."},
        404: {"description": "Email not found."},
        503: {"description": "AI provider unavailable."},
    },
)
async def summarize_email(
    body: SummarizeRequest,
    account: CurrentGmailAccount,
    db: AsyncSession = Depends(get_db),
) -> SummarizeResponse:
    """Generate a 1-2 sentence summary of the email using the local AI model."""
    email = await email_repo.get_by_id(db, uuid.UUID(body.email_id), account.id)
    if email is None:
        raise HTTPException(status_code=404, detail="Email not found.")

    try:
        summary = await ai_service.summarize_email(
            subject=email.subject,
            snippet=email.snippet,
            sender=email.sender_email,
        )
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"AI provider error: {exc}") from exc

    return SummarizeResponse(email_id=body.email_id, summary=summary)


@router.post(
    "/suggest-labels",
    response_model=SuggestLabelsResponse,
    summary="Suggest labels for an email using AI",
    responses={
        200: {"description": "List of suggested label names."},
        404: {"description": "Email not found."},
        503: {"description": "AI provider unavailable."},
    },
)
async def suggest_labels(
    body: SuggestLabelsRequest,
    account: CurrentGmailAccount,
    db: AsyncSession = Depends(get_db),
) -> SuggestLabelsResponse:
    """Suggest 1-3 label names for an email using the local AI model."""
    email = await email_repo.get_by_id(db, uuid.UUID(body.email_id), account.id)
    if email is None:
        raise HTTPException(status_code=404, detail="Email not found.")

    try:
        labels = await ai_service.suggest_labels(
            subject=email.subject,
            snippet=email.snippet,
            sender=email.sender_email,
        )
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"AI provider error: {exc}") from exc

    return SuggestLabelsResponse(email_id=body.email_id, labels=labels)


@router.post(
    "/draft-reply",
    response_model=DraftReplyResponse,
    summary="Draft a reply to an email using AI",
    responses={
        200: {"description": "AI-drafted reply text."},
        404: {"description": "Email not found."},
        503: {"description": "AI provider unavailable."},
    },
)
async def draft_reply(
    body: DraftReplyRequest,
    account: CurrentGmailAccount,
    db: AsyncSession = Depends(get_db),
) -> DraftReplyResponse:
    """Draft a reply to the email using the local AI model."""
    email = await email_repo.get_by_id(db, uuid.UUID(body.email_id), account.id)
    if email is None:
        raise HTTPException(status_code=404, detail="Email not found.")

    try:
        draft = await ai_service.draft_reply(
            subject=email.subject,
            body=body.body or email.snippet or "",
            sender=email.sender_email,
            sender_name=email.sender_name,
        )
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"AI provider error: {exc}") from exc

    return DraftReplyResponse(email_id=body.email_id, draft=draft)


@router.post(
    "/improve",
    response_model=ImproveResponse,
    summary="Improve email text with AI",
    responses={
        200: {"description": "Improved text."},
        422: {"description": "Invalid tone or empty text."},
        503: {"description": "AI provider unavailable."},
    },
)
async def improve_text(
    body: ImproveRequest,
    account: CurrentGmailAccount,
) -> ImproveResponse:
    """Rewrite email body text according to the requested tone/style instruction."""
    instruction = TONE_INSTRUCTIONS.get(body.tone)
    if not instruction:
        raise HTTPException(
            status_code=422,
            detail=f"Unknown tone '{body.tone}'. Valid: {list(TONE_INSTRUCTIONS)}",
        )
    if not body.text.strip():
        raise HTTPException(status_code=422, detail="Text cannot be empty.")
    try:
        improved = await ai_service.improve_text(text=body.text, instruction=instruction)
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"AI provider error: {exc}") from exc
    return ImproveResponse(improved=improved, tone=body.tone)


@router.post(
    "/search",
    response_model=NLSearchResponse,
    summary="Natural language email search",
    responses={
        200: {"description": "Emails matching the natural language query."},
        503: {"description": "AI provider unavailable."},
    },
)
async def nl_search(
    body: NLSearchRequest,
    account: CurrentGmailAccount,
    db: AsyncSession = Depends(get_db),
) -> NLSearchResponse:
    """
    Translate a natural language query to Gmail operators, then run the search.
    Returns matched emails alongside the translated query for transparency.
    """
    try:
        translated = await ai_service.natural_language_search(body.query)
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"AI provider error: {exc}") from exc

    emails, total = await email_repo.list_emails(
        db,
        account.id,
        search=translated or body.query,
        per_page=20,
    )
    return NLSearchResponse(
        query=body.query,
        translated_query=translated,
        emails=[
            {
                "id": str(e.id),
                "subject": e.subject,
                "sender_name": e.sender_name,
                "sender_email": e.sender_email,
                "snippet": e.snippet,
                "date": (
                    datetime.fromtimestamp(e.date / 1000, UTC).isoformat() if e.date else None
                ),
                "is_read": e.is_read,
                "is_starred": e.is_starred,
            }
            for e in emails
        ],
        total=total,
    )
