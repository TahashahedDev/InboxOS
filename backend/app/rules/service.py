"""
Rule evaluation engine.

Evaluates conditions against Email rows in Python — no SQL for condition
matching so we can support arbitrary operators (regex, not_contains, etc.)
without fighting the ORM.

For large inboxes the scan is batched: 500 emails per page, max 10k total.
"""

from __future__ import annotations

import re
import uuid

import structlog
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.models import GmailAccount
from app.emails.models import Email
from app.emails.repository import email_repo
from app.emails.schemas import EmailOut
from app.rules.repository import rule_repo
from app.rules.schemas import RuleRunResponse, RuleSimulateResponse

logger = structlog.get_logger(__name__)

_SCAN_PAGE_SIZE = 500
_MAX_SCAN = 10_000  # hard cap to prevent runaway queries


def _field_text(email: Email, field: str) -> str:
    if field == "sender":
        return f"{email.sender_email or ''} {email.sender_name or ''}".lower()
    if field == "domain":
        addr = email.sender_email or ""
        return addr.split("@")[-1].lower() if "@" in addr else ""
    if field == "subject":
        return (email.subject or "").lower()
    if field == "snippet":
        return (email.snippet or "").lower()
    if field == "label":
        return " ".join(lbl.lower() for lbl in (email.label_ids or []))
    return ""


def _evaluate_condition(email: Email, condition: dict) -> bool:
    text = _field_text(email, condition["field"])
    value = condition["value"].lower()
    op = condition["operator"]

    if op == "contains":
        return value in text
    if op == "not_contains":
        return value not in text
    if op == "equals":
        return text == value
    if op == "not_equals":
        return text != value
    if op == "starts_with":
        return text.startswith(value)
    if op == "ends_with":
        return text.endswith(value)
    if op == "matches_regex":
        try:
            return bool(re.search(value, text, re.IGNORECASE))
        except re.error:
            return False
    return False


def matches_rule(email: Email, conditions: list[dict], match_mode: str) -> bool:
    if not conditions:
        return False
    results = (_evaluate_condition(email, c) for c in conditions)
    return all(results) if match_mode == "all" else any(results)


async def _scan_matching(
    db: AsyncSession,
    gmail_account_id: uuid.UUID,
    conditions: list[dict],
    match_mode: str,
    max_results: int,
) -> list[Email]:
    """Scan emails in batches, return those matching conditions (up to max_results)."""
    matching: list[Email] = []
    page = 1
    scanned = 0

    while scanned < _MAX_SCAN:
        batch, _ = await email_repo.list_emails(
            db, gmail_account_id, page=page, per_page=_SCAN_PAGE_SIZE
        )
        if not batch:
            break
        for email in batch:
            if matches_rule(email, conditions, match_mode):
                matching.append(email)
                if len(matching) >= max_results:
                    return matching
        scanned += len(batch)
        if len(batch) < _SCAN_PAGE_SIZE:
            break
        page += 1

    return matching


class RuleService:
    async def simulate(
        self,
        db: AsyncSession,
        gmail_account_id: uuid.UUID,
        conditions: list[dict],
        match_mode: str,
        limit: int,
    ) -> RuleSimulateResponse:
        matching = await _scan_matching(db, gmail_account_id, conditions, match_mode, _MAX_SCAN)
        total = len(matching)
        sample = [EmailOut.model_validate(e).model_dump() for e in matching[:limit]]
        return RuleSimulateResponse(emails=sample, total_matches=total)

    async def run_rule(
        self,
        db: AsyncSession,
        rule_id: uuid.UUID,
        account: GmailAccount,
        dry_run: bool = False,
    ) -> RuleRunResponse:
        rule = await rule_repo.get_by_id(db, rule_id, account.id)
        if rule is None:
            from fastapi import HTTPException

            raise HTTPException(status_code=404, detail="Rule not found.")

        matching = await _scan_matching(db, account.id, rule.conditions, rule.match_mode, _MAX_SCAN)
        matched = len(matching)
        applied = 0

        if not dry_run and matching:
            applied = await _apply_actions(db, account, matching, rule.actions)
            await rule_repo.update_run_stats(db, rule_id, matched)

        logger.info(
            "rules.run",
            rule_id=str(rule_id),
            matched=matched,
            applied=applied,
            dry_run=dry_run,
        )
        return RuleRunResponse(
            rule_id=str(rule_id),
            matched=matched,
            applied=applied,
            dry_run=dry_run,
        )


async def _apply_actions(
    db: AsyncSession,
    account: GmailAccount,
    emails: list[Email],
    actions: list[dict],
) -> int:
    """Apply all rule actions to the matching emails. Returns number affected."""
    from app.auth.service import auth_service
    from app.emails.constants import DB_FIELD_MAP, GMAIL_LABEL_MAP
    from app.emails.repository import email_repo
    from app.providers.gmail.provider import GmailProvider

    credentials = await auth_service.get_valid_credentials(db, account)
    provider = GmailProvider(credentials)
    gmail_msg_ids = [e.gmail_message_id for e in emails]
    email_uuids = [e.id for e in emails]

    for action in actions:
        action_type = action["type"]

        if action_type in ("label", "unlabel"):
            label_id = action.get("params", {}).get("label_id")
            if label_id:
                if action_type == "label":
                    await provider.batch_modify_labels(gmail_msg_ids, [label_id], [])
                else:
                    await provider.batch_modify_labels(gmail_msg_ids, [], [label_id])
        else:
            if action_type == "trash":
                await provider.batch_modify_labels(gmail_msg_ids, ["TRASH"], ["INBOX"])
                db_fields = DB_FIELD_MAP.get(action_type, {})
                if db_fields:
                    await email_repo.bulk_update(db, email_uuids, account.id, **db_fields)
            else:
                label_change = GMAIL_LABEL_MAP.get(action_type)
                if label_change:
                    add_lbls, rm_lbls = label_change
                    await provider.batch_modify_labels(gmail_msg_ids, add_lbls, rm_lbls)
                db_fields = DB_FIELD_MAP.get(action_type, {})
                if db_fields:
                    await email_repo.bulk_update(db, email_uuids, account.id, **db_fields)

    return len(emails)


rule_service = RuleService()
