from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.rules.models import Rule


class RuleRepository:
    async def create(
        self,
        db: AsyncSession,
        gmail_account_id: uuid.UUID,
        name: str,
        description: str | None,
        match_mode: str,
        conditions: list[dict],
        actions: list[dict],
        priority: int = 0,
    ) -> Rule:
        rule = Rule(
            gmail_account_id=gmail_account_id,
            name=name,
            description=description,
            match_mode=match_mode,
            conditions=conditions,
            actions=actions,
            priority=priority,
        )
        db.add(rule)
        await db.commit()
        await db.refresh(rule)
        return rule

    async def list_for_account(self, db: AsyncSession, gmail_account_id: uuid.UUID) -> list[Rule]:
        q = (
            select(Rule)
            .where(Rule.gmail_account_id == gmail_account_id)
            .order_by(Rule.priority.desc(), Rule.created_at.desc())
        )
        return list((await db.execute(q)).scalars().all())

    async def get_by_id(
        self, db: AsyncSession, rule_id: uuid.UUID, gmail_account_id: uuid.UUID
    ) -> Rule | None:
        q = select(Rule).where(Rule.id == rule_id, Rule.gmail_account_id == gmail_account_id)
        return (await db.execute(q)).scalar_one_or_none()

    async def update(
        self,
        db: AsyncSession,
        rule: Rule,
        **fields,
    ) -> Rule:
        for key, value in fields.items():
            setattr(rule, key, value)
        await db.commit()
        await db.refresh(rule)
        return rule

    async def delete(self, db: AsyncSession, rule: Rule) -> None:
        await db.delete(rule)
        await db.commit()

    async def update_run_stats(self, db: AsyncSession, rule_id: uuid.UUID, matched: int) -> None:
        """Increment run_count and stamp last_run_at after a successful run."""
        await db.execute(
            update(Rule)
            .where(Rule.id == rule_id)
            .values(
                run_count=Rule.run_count + 1,
                last_run_at=datetime.now(UTC),
            )
        )
        await db.commit()


rule_repo = RuleRepository()
