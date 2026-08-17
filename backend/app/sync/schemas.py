from __future__ import annotations

from pydantic import BaseModel, field_validator


class SyncJobOut(BaseModel):
    id: str
    sync_type: str
    status: str
    total_messages: int | None
    processed_messages: int
    progress_pct: float
    started_at: int | None
    completed_at: int | None
    error_message: str | None

    model_config = {"from_attributes": True}

    @field_validator("id", mode="before")
    @classmethod
    def uuid_to_str(cls, v: object) -> str:
        return str(v)

    @field_validator("progress_pct", mode="before")
    @classmethod
    def compute_pct(cls, v: object, info: object) -> float:
        # This is overridden in the service when building the response
        return float(v) if v is not None else 0.0


class SyncStatusResponse(BaseModel):
    job: SyncJobOut | None


class StartSyncResponse(BaseModel):
    job_id: str
    status: str
    message: str
