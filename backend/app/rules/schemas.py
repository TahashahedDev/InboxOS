from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator

ConditionField = Literal["sender", "domain", "subject", "snippet", "label"]
ConditionOperator = Literal[
    "contains",
    "not_contains",
    "equals",
    "not_equals",
    "starts_with",
    "ends_with",
    "matches_regex",
]
RuleActionType = Literal[
    "archive",
    "unarchive",
    "trash",
    "mark_read",
    "mark_unread",
    "star",
    "unstar",
    "label",
    "unlabel",
]


class Condition(BaseModel):
    field: ConditionField
    operator: ConditionOperator
    value: str


class RuleAction(BaseModel):
    type: RuleActionType
    params: dict[str, Any] = {}


class RuleCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)
    description: str | None = None
    match_mode: Literal["all", "any"] = "all"
    conditions: list[Condition] = Field(..., min_length=1)
    actions: list[RuleAction] = Field(..., min_length=1)
    priority: int = Field(default=0, ge=0, le=1000)


class RuleUpdate(BaseModel):
    name: str | None = Field(None, max_length=255)
    description: str | None = None
    match_mode: Literal["all", "any"] | None = None
    conditions: list[Condition] | None = None
    actions: list[RuleAction] | None = None
    is_enabled: bool | None = None
    priority: int | None = Field(default=None, ge=0, le=1000)


class RuleOut(BaseModel):
    id: str
    name: str
    description: str | None
    is_enabled: bool
    match_mode: str
    conditions: list[dict]
    actions: list[dict]
    priority: int
    run_count: int
    last_run_at: str | None
    created_at: str

    model_config = {"from_attributes": True}

    @field_validator("id", mode="before")
    @classmethod
    def uuid_to_str(cls, v: object) -> str:
        return str(v)

    @field_validator("last_run_at", "created_at", mode="before")
    @classmethod
    def dt_to_str(cls, v: object) -> str | None:
        if v is None:
            return None
        return v.isoformat() if hasattr(v, "isoformat") else str(v)


class RuleSimulateRequest(BaseModel):
    conditions: list[Condition] = Field(..., min_length=1)
    match_mode: Literal["all", "any"] = "all"
    limit: int = Field(default=20, ge=1, le=100)


class RuleSimulateResponse(BaseModel):
    emails: list[dict]
    total_matches: int


class RuleRunResponse(BaseModel):
    rule_id: str
    matched: int
    applied: int
    dry_run: bool
