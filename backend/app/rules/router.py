from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import CurrentGmailAccount
from app.db.session import get_db
from app.rules.repository import rule_repo
from app.rules.schemas import (
    RuleCreate,
    RuleOut,
    RuleRunResponse,
    RuleSimulateRequest,
    RuleSimulateResponse,
    RuleUpdate,
)
from app.rules.service import rule_service

router = APIRouter(prefix="/rules", tags=["rules"])


@router.get(
    "",
    response_model=list[RuleOut],
    summary="List automation rules",
    responses={
        200: {"description": "Rules for the connected account, ordered by creation date."},
        401: {"description": "Not authenticated."},
        403: {"description": "No connected Gmail account."},
    },
)
async def list_rules(
    account: CurrentGmailAccount,
    db: AsyncSession = Depends(get_db),
) -> list[RuleOut]:
    """Return all automation rules for the connected Gmail account."""
    rules = await rule_repo.list_for_account(db, account.id)
    return [RuleOut.model_validate(r) for r in rules]


@router.post(
    "",
    response_model=RuleOut,
    status_code=201,
    summary="Create automation rule",
    responses={
        201: {"description": "Rule created successfully."},
        401: {"description": "Not authenticated."},
        403: {"description": "No connected Gmail account."},
        422: {"description": "Validation error — missing conditions or actions."},
    },
)
async def create_rule(
    body: RuleCreate,
    account: CurrentGmailAccount,
    db: AsyncSession = Depends(get_db),
) -> RuleOut:
    """
    Create a new automation rule.

    A rule has:
    - One or more **conditions** (field + operator + value)
    - One or more **actions** to apply when conditions match
    - A `match_mode` of `"all"` (AND) or `"any"` (OR)

    Rules do not run automatically — use `POST /rules/{id}/run` to execute them,
    or `POST /rules/simulate` to preview matches without applying actions.

    **Example: Archive newsletters**
    ```json
    {
      "name": "Archive newsletters",
      "match_mode": "any",
      "conditions": [
        {"field": "sender", "operator": "contains", "value": "newsletter"},
        {"field": "subject", "operator": "contains", "value": "unsubscribe"}
      ],
      "actions": [{"type": "archive"}]
    }
    ```
    """
    rule = await rule_repo.create(
        db,
        gmail_account_id=account.id,
        name=body.name,
        description=body.description,
        match_mode=body.match_mode,
        conditions=[c.model_dump() for c in body.conditions],
        actions=[a.model_dump() for a in body.actions],
        priority=body.priority,
    )
    return RuleOut.model_validate(rule)


@router.get(
    "/{rule_id}",
    response_model=RuleOut,
    summary="Get rule by ID",
    responses={
        200: {"description": "Rule details."},
        401: {"description": "Not authenticated."},
        403: {"description": "No connected Gmail account."},
        404: {"description": "Rule not found."},
    },
)
async def get_rule(
    rule_id: uuid.UUID,
    account: CurrentGmailAccount,
    db: AsyncSession = Depends(get_db),
) -> RuleOut:
    """Return a single rule by its UUID."""
    rule = await rule_repo.get_by_id(db, rule_id, account.id)
    if rule is None:
        raise HTTPException(status_code=404, detail="Rule not found.")
    return RuleOut.model_validate(rule)


@router.put(
    "/{rule_id}",
    response_model=RuleOut,
    summary="Update rule",
    responses={
        200: {"description": "Rule updated successfully."},
        401: {"description": "Not authenticated."},
        403: {"description": "No connected Gmail account."},
        404: {"description": "Rule not found."},
    },
)
async def update_rule(
    rule_id: uuid.UUID,
    body: RuleUpdate,
    account: CurrentGmailAccount,
    db: AsyncSession = Depends(get_db),
) -> RuleOut:
    """
    Update an existing rule. All fields are optional — only provided fields are changed.

    To enable or disable a rule without modifying other fields, prefer
    `PATCH /rules/{id}/enabled` which is more explicit.
    """
    rule = await rule_repo.get_by_id(db, rule_id, account.id)
    if rule is None:
        raise HTTPException(status_code=404, detail="Rule not found.")

    updates: dict = {}
    if body.name is not None:
        updates["name"] = body.name
    if body.description is not None:
        updates["description"] = body.description
    if body.match_mode is not None:
        updates["match_mode"] = body.match_mode
    if body.conditions is not None:
        updates["conditions"] = [c.model_dump() for c in body.conditions]
    if body.actions is not None:
        updates["actions"] = [a.model_dump() for a in body.actions]
    if body.is_enabled is not None:
        updates["is_enabled"] = body.is_enabled
    if body.priority is not None:
        updates["priority"] = body.priority

    rule = await rule_repo.update(db, rule, **updates)
    return RuleOut.model_validate(rule)


@router.patch(
    "/{rule_id}/enabled",
    response_model=RuleOut,
    summary="Enable or disable rule",
    responses={
        200: {"description": "Rule enabled/disabled state updated."},
        401: {"description": "Not authenticated."},
        403: {"description": "No connected Gmail account."},
        404: {"description": "Rule not found."},
    },
)
async def toggle_rule(
    rule_id: uuid.UUID,
    account: CurrentGmailAccount,
    db: AsyncSession = Depends(get_db),
    enabled: bool = Query(..., description="true to enable, false to disable"),
) -> RuleOut:
    """Toggle a rule's enabled state without modifying any other fields."""
    rule = await rule_repo.get_by_id(db, rule_id, account.id)
    if rule is None:
        raise HTTPException(status_code=404, detail="Rule not found.")
    rule = await rule_repo.update(db, rule, is_enabled=enabled)
    return RuleOut.model_validate(rule)


@router.delete(
    "/{rule_id}",
    status_code=204,
    summary="Delete rule",
    responses={
        204: {"description": "Rule deleted."},
        401: {"description": "Not authenticated."},
        403: {"description": "No connected Gmail account."},
        404: {"description": "Rule not found."},
    },
)
async def delete_rule(
    rule_id: uuid.UUID,
    account: CurrentGmailAccount,
    db: AsyncSession = Depends(get_db),
) -> None:
    """Permanently delete a rule. This does not undo any actions previously applied by the rule."""
    rule = await rule_repo.get_by_id(db, rule_id, account.id)
    if rule is None:
        raise HTTPException(status_code=404, detail="Rule not found.")
    await rule_repo.delete(db, rule)


@router.post(
    "/{rule_id}/run",
    response_model=RuleRunResponse,
    summary="Run rule against inbox",
    responses={
        200: {"description": "Match count and (if not dry_run) applied count."},
        401: {"description": "Not authenticated."},
        403: {"description": "No connected Gmail account."},
        404: {"description": "Rule not found."},
    },
)
async def run_rule(
    rule_id: uuid.UUID,
    account: CurrentGmailAccount,
    db: AsyncSession = Depends(get_db),
    dry_run: bool = Query(
        default=False,
        description="If true, scan and count matches but do not apply any actions (safe preview)",
    ),
) -> RuleRunResponse:
    """
    Run a rule against the connected Gmail inbox.

    Scans up to 10,000 emails (batched, 500 per page). Emails matching the rule's
    conditions are returned with `matched`. If `dry_run=false`, all rule actions
    are applied to matching emails in Gmail and the database.

    After a successful non-dry-run, `run_count` and `last_run_at` on the rule are updated.

    **Always run with `dry_run=true` first to preview the scope of changes.**
    """
    return await rule_service.run_rule(db, rule_id, account, dry_run=dry_run)


@router.post(
    "/simulate",
    response_model=RuleSimulateResponse,
    summary="Preview rule conditions",
    responses={
        200: {"description": "List of matching emails (up to `limit`) and total match count."},
        401: {"description": "Not authenticated."},
        403: {"description": "No connected Gmail account."},
        422: {"description": "Validation error — conditions must not be empty."},
    },
)
async def simulate_rule(
    body: RuleSimulateRequest,
    account: CurrentGmailAccount,
    db: AsyncSession = Depends(get_db),
) -> RuleSimulateResponse:
    """
    Preview which existing emails would match a set of conditions.

    Useful for testing conditions before saving a rule. Returns matching email
    samples (up to `limit`) and the total count of all matches. No actions are applied.

    Scans up to 10,000 emails in the local database.
    """
    return await rule_service.simulate(
        db,
        account.id,
        [c.model_dump() for c in body.conditions],
        body.match_mode,
        body.limit,
    )
