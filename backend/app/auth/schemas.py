from datetime import datetime
from uuid import UUID

from pydantic import BaseModel


class UserOut(BaseModel):
    id: UUID
    email: str
    display_name: str | None
    avatar_url: str | None
    created_at: datetime

    model_config = {"from_attributes": True}


class GmailAccountOut(BaseModel):
    id: UUID
    email: str
    display_name: str | None
    is_active: bool
    last_full_sync_at: datetime | None
    gmail_history_id: str | None

    model_config = {"from_attributes": True}


class OutlookAccountOut(BaseModel):
    id: UUID
    email: str
    display_name: str | None
    is_active: bool
    last_full_sync_at: datetime | None
    delta_token: str | None

    model_config = {"from_attributes": True}


class AuthURLResponse(BaseModel):
    url: str


class ConnectedAccountOut(BaseModel):
    id: UUID
    provider: str  # "gmail" | "outlook"
    email: str
    display_name: str | None


class MeResponse(BaseModel):
    user: UserOut
    gmail_account: GmailAccountOut | None
    outlook_account: OutlookAccountOut | None
    accounts: list[ConnectedAccountOut] = []


class ConnectStatusResponse(BaseModel):
    connected: bool
    gmail_account: GmailAccountOut | None
