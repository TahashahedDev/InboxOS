"""
GET /api/v1/accounts — list all connected email accounts for the current user.
"""

from __future__ import annotations

from fastapi import APIRouter

from app.auth.dependencies import AllConnectedAccounts

router = APIRouter(prefix="/accounts", tags=["accounts"])


@router.get("", summary="List all connected email accounts")
async def list_accounts(accounts: AllConnectedAccounts) -> list[dict]:
    """Returns all connected Gmail and Outlook accounts for the authenticated user."""
    return [
        {
            "id": str(acc.id),
            "provider": acc.provider,
            "email": acc.email,
            "display_name": acc.display_name,
        }
        for acc in accounts
    ]
