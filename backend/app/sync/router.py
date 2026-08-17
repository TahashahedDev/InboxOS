from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import CurrentGmailAccount, CurrentOutlookAccount
from app.db.session import get_db
from app.sync.schemas import StartSyncResponse, SyncStatusResponse

router = APIRouter(prefix="/sync", tags=["sync"])


# ---------------------------------------------------------------------------
# Gmail sync routes
# ---------------------------------------------------------------------------


@router.post(
    "/start",
    response_model=StartSyncResponse,
    summary="Start Gmail sync (auto-detect incremental vs full)",
    description=(
        "Starts a Gmail sync job. Uses the History API for incremental sync if a history ID"
        " exists; falls back to a full sync on first run or after a gap. "
        "If a sync is already running, returns the existing job. "
        "Pass `force_full=true` to bypass incremental and run a full re-sync."
    ),
    responses={
        401: {"description": "Not authenticated or no Gmail account connected"},
        409: {"description": "Sync already in progress (existing job returned)"},
    },
)
async def start_sync(
    account: CurrentGmailAccount,
    db: AsyncSession = Depends(get_db),
    force_full: bool = False,
) -> StartSyncResponse:
    from app.sync.service import sync_service

    return await sync_service.start_sync(db, account.id, sync_type="auto", force_full=force_full)


@router.post(
    "/incremental",
    response_model=StartSyncResponse,
    summary="Force an incremental Gmail sync",
    description=(
        "Forces an incremental sync using the Gmail History API. "
        "Requires a valid `historyId` — will error if no prior full sync has been completed. "
        "Prefer `/sync/start` which handles the full-vs-incremental decision automatically."
    ),
    responses={
        401: {"description": "Not authenticated or no Gmail account connected"},
        422: {"description": "No history ID available — run a full sync first"},
    },
)
async def start_incremental_sync(
    account: CurrentGmailAccount,
    db: AsyncSession = Depends(get_db),
) -> StartSyncResponse:
    from app.sync.service import sync_service

    return await sync_service.start_sync(db, account.id, sync_type="incremental")


@router.post(
    "/force",
    response_model=StartSyncResponse,
    summary="Force a full Gmail re-sync",
    description=(
        "Clears the existing history ID and performs a full re-sync from scratch. "
        "Use this to recover from a corrupt or stale sync state. "
        "Note: large mailboxes may take several minutes."
    ),
    responses={
        401: {"description": "Not authenticated or no Gmail account connected"},
    },
)
async def force_full_sync(
    account: CurrentGmailAccount,
    db: AsyncSession = Depends(get_db),
) -> StartSyncResponse:
    from app.sync.service import sync_service

    return await sync_service.start_sync(db, account.id, sync_type="full", force_full=True)


@router.get(
    "/status",
    response_model=SyncStatusResponse,
    summary="Get Gmail sync status",
    description=(
        "Returns the current sync job status for the connected Gmail account. "
        "`status` is one of: `pending`, `running`, `completed`, `failed`. "
        "`progress_pct` is null until the total message count is known. "
        "Poll this endpoint to track sync progress."
    ),
    responses={
        401: {"description": "Not authenticated or no Gmail account connected"},
    },
)
async def sync_status(
    account: CurrentGmailAccount,
    db: AsyncSession = Depends(get_db),
) -> SyncStatusResponse:
    from app.sync.service import sync_service

    return await sync_service.get_status(db, account.id)


# ---------------------------------------------------------------------------
# Outlook sync routes
# ---------------------------------------------------------------------------


@router.post(
    "/outlook/start",
    response_model=StartSyncResponse,
    summary="Start Outlook sync (auto-detect incremental vs full)",
    description=(
        "Starts an Outlook sync job. Uses Microsoft Graph delta queries for incremental sync "
        "if a delta link exists from a prior sync; falls back to a full sync on first run. "
        "Pass `force_full=true` to bypass incremental and run a full re-sync. "
        "This endpoint also serves as the incremental sync endpoint for Outlook — "
        "there is no separate `/outlook/incremental` route."
    ),
    responses={
        403: {"description": "No Outlook account connected"},
        401: {"description": "Not authenticated"},
    },
)
async def outlook_start_sync(
    account: CurrentOutlookAccount,
    db: AsyncSession = Depends(get_db),
    force_full: bool = False,
) -> StartSyncResponse:
    from app.sync.outlook_service import outlook_sync_service

    return await outlook_sync_service.start_sync(
        db, account.id, sync_type="auto", force_full=force_full
    )


@router.post(
    "/outlook/force",
    response_model=StartSyncResponse,
    summary="Force a full Outlook re-sync",
    description=(
        "Clears the existing delta link and performs a full re-sync from scratch. "
        "Use this to recover from a stale or broken sync state."
    ),
    responses={
        403: {"description": "No Outlook account connected"},
        401: {"description": "Not authenticated"},
    },
)
async def outlook_force_full_sync(
    account: CurrentOutlookAccount,
    db: AsyncSession = Depends(get_db),
) -> StartSyncResponse:
    from app.sync.outlook_service import outlook_sync_service

    return await outlook_sync_service.start_sync(db, account.id, sync_type="full", force_full=True)


@router.get(
    "/outlook/status",
    response_model=SyncStatusResponse,
    summary="Get Outlook sync status",
    description=(
        "Returns the current sync job status for the connected Outlook account. "
        "`status` is one of: `pending`, `running`, `completed`, `failed`. "
        "Poll this endpoint to track sync progress."
    ),
    responses={
        403: {"description": "No Outlook account connected"},
        401: {"description": "Not authenticated"},
    },
)
async def outlook_sync_status(
    account: CurrentOutlookAccount,
    db: AsyncSession = Depends(get_db),
) -> SyncStatusResponse:
    from app.sync.outlook_service import outlook_sync_service

    return await outlook_sync_service.get_status(db, account.id)
