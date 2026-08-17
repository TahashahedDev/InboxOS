"""
Gmail API routes.

GET  /api/v1/gmail/profile         → Gmail account profile
GET  /api/v1/gmail/labels          → All labels with local DB counts
POST /api/v1/gmail/labels          → Create a new label
PATCH /api/v1/gmail/labels/{id}    → Rename / recolor a label
DELETE /api/v1/gmail/labels/{id}   → Delete a label
"""

import structlog
from fastapi import APIRouter

from app.auth.dependencies import CurrentGmailAccount
from app.dependencies import DBSession
from app.gmail.schemas import (
    GmailProfileOut,
    LabelCreateRequest,
    LabelOut,
    LabelUpdateRequest,
)
from app.gmail.service import gmail_service

router = APIRouter(prefix="/gmail", tags=["gmail"])
logger = structlog.get_logger(__name__)


@router.get(
    "/profile",
    response_model=GmailProfileOut,
    summary="Get Gmail profile",
    responses={
        200: {"description": "Gmail account profile (email, name, avatar URL, message count)."},
        401: {"description": "Not authenticated."},
        403: {"description": "No active Gmail account connected."},
    },
)
async def get_gmail_profile(account: CurrentGmailAccount, db: DBSession) -> GmailProfileOut:
    """
    Return the Gmail profile for the connected account.
    Fetches live data from the Gmail API (name, email, photo URL, message count).
    """
    return await gmail_service.get_profile(db, account)


@router.get(
    "/labels",
    response_model=list[LabelOut],
    summary="List Gmail labels with local email counts",
    responses={
        200: {"description": "All labels (system + user) with email count from local DB."},
        401: {"description": "Not authenticated."},
        403: {"description": "No active Gmail account connected."},
    },
)
async def list_labels(account: CurrentGmailAccount, db: DBSession) -> list[LabelOut]:
    """
    Return all Gmail labels with a `count` field indicating how many emails in the
    local database carry that label. System labels and user labels are both included.
    """
    return await gmail_service.list_labels(db, account)


@router.post(
    "/labels",
    response_model=LabelOut,
    status_code=201,
    summary="Create a Gmail label",
    responses={
        201: {"description": "New label created in Gmail and returned."},
        400: {"description": "Label name already exists or is invalid."},
        401: {"description": "Not authenticated."},
        403: {"description": "No active Gmail account connected."},
    },
)
async def create_label(
    body: LabelCreateRequest,
    account: CurrentGmailAccount,
    db: DBSession,
) -> LabelOut:
    """
    Create a new label in Gmail. The label is immediately available for email organization.
    Optionally set a background and text color using Gmail color hex codes.
    """
    return await gmail_service.create_label(db, account, body)


@router.patch(
    "/labels/{label_id}",
    response_model=LabelOut,
    summary="Rename or recolor a Gmail label",
    responses={
        200: {"description": "Label updated and returned."},
        401: {"description": "Not authenticated."},
        403: {"description": "No active Gmail account connected."},
        404: {"description": "Label not found."},
    },
)
async def update_label(
    label_id: str,
    body: LabelUpdateRequest,
    account: CurrentGmailAccount,
    db: DBSession,
) -> LabelOut:
    """
    Update a Gmail label's name and/or color. Only provided fields are changed.
    System labels (INBOX, SENT, TRASH, etc.) cannot be renamed.
    """
    return await gmail_service.update_label(db, account, label_id, body)


@router.delete(
    "/labels/{label_id}",
    status_code=204,
    summary="Delete a Gmail label",
    responses={
        204: {"description": "Label deleted. Emails lose the label but are not deleted."},
        401: {"description": "Not authenticated."},
        403: {"description": "No active Gmail account connected."},
        404: {"description": "Label not found."},
    },
)
async def delete_label(
    label_id: str,
    account: CurrentGmailAccount,
    db: DBSession,
) -> None:
    """
    Permanently delete a Gmail label. Emails that had this label are NOT deleted —
    they simply lose the label. System labels cannot be deleted.
    """
    await gmail_service.delete_label(db, account, label_id)
