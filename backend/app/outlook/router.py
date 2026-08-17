"""
Outlook-specific API routes.

GET  /api/v1/outlook/folders            → List mail folders
POST /api/v1/outlook/folders            → Create folder
PATCH /api/v1/outlook/folders/{id}      → Rename folder
DELETE /api/v1/outlook/folders/{id}     → Delete folder
POST /api/v1/outlook/messages/{id}/move → Move message to folder
"""

from __future__ import annotations

from fastapi import APIRouter

from app.auth.dependencies import CurrentOutlookAccount
from app.auth.outlook_service import outlook_auth_service
from app.dependencies import DBSession
from app.outlook.schemas import CreateFolderRequest, FolderOut, RenameFolderRequest
from app.providers.outlook.provider import OutlookProvider

router = APIRouter(prefix="/outlook", tags=["outlook"])


@router.get("/folders", response_model=list[FolderOut], summary="List Outlook mail folders")
async def list_folders(account: CurrentOutlookAccount, db: DBSession) -> list[FolderOut]:
    access_token = await outlook_auth_service.get_valid_access_token(db, account)
    provider = OutlookProvider(access_token)
    labels = await provider.list_labels()
    return [FolderOut(id=lbl.id, name=lbl.name, type=lbl.type) for lbl in labels]


@router.post("/folders", response_model=FolderOut, summary="Create a new mail folder")
async def create_folder(
    body: CreateFolderRequest, account: CurrentOutlookAccount, db: DBSession
) -> FolderOut:
    access_token = await outlook_auth_service.get_valid_access_token(db, account)
    provider = OutlookProvider(access_token)
    folder = await provider.create_folder(body.name)
    return FolderOut(id=folder["id"], name=folder["displayName"], type="user")


@router.patch("/folders/{folder_id}", response_model=FolderOut, summary="Rename a mail folder")
async def rename_folder(
    folder_id: str,
    body: RenameFolderRequest,
    account: CurrentOutlookAccount,
    db: DBSession,
) -> FolderOut:
    access_token = await outlook_auth_service.get_valid_access_token(db, account)
    provider = OutlookProvider(access_token)
    folder = await provider.rename_folder(folder_id, body.name)
    return FolderOut(id=folder["id"], name=folder["displayName"], type="user")


@router.delete("/folders/{folder_id}", summary="Delete a mail folder")
async def delete_folder(folder_id: str, account: CurrentOutlookAccount, db: DBSession) -> dict:
    access_token = await outlook_auth_service.get_valid_access_token(db, account)
    provider = OutlookProvider(access_token)
    await provider.delete_folder(folder_id)
    return {"status": "ok"}


@router.post("/messages/{message_id}/move", summary="Move a message to a different folder")
async def move_message(
    message_id: str,
    folder_id: str,
    account: CurrentOutlookAccount,
    db: DBSession,
) -> dict:
    access_token = await outlook_auth_service.get_valid_access_token(db, account)
    provider = OutlookProvider(access_token)
    await provider.move_to_folder(message_id, folder_id)
    return {"status": "ok"}
