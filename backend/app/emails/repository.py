"""
EmailRepository — all DB access for Email and SyncJob models.
No business logic lives here — only query construction.
"""

from __future__ import annotations

import uuid
from typing import Literal

import structlog
from sqlalchemy import case, cast, func, literal, literal_column, or_, select, update
from sqlalchemy.dialects.postgresql import JSONB as _JSONB
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.emails.classifier import CATEGORY_FILTERS
from app.emails.models import Email, SyncJob
from app.emails.schemas import EmailStatsResponse
from app.emails.search import build_search_filter, parse_query

# System Gmail label IDs that map to indexed boolean columns.
# Querying via flags is consistent with how bulk actions maintain state
# and uses indexed columns for better performance.
_LABEL_FLAG_MAP: dict[str, tuple] = {
    "INBOX": (Email.is_inbox, True),
    "STARRED": (Email.is_starred, True),
    "IMPORTANT": (Email.is_important, True),
    "UNREAD": (Email.is_read, False),
}

logger = structlog.get_logger(__name__)

Provider = Literal["gmail", "outlook"]


def _account_col(provider: Provider):
    """Return the column expression for filtering by provider account."""
    return Email.outlook_account_id if provider == "outlook" else Email.gmail_account_id


def _multi_account_cond(accounts: list):
    """Build an OR condition across all provided ConnectedAccounts."""
    if not accounts:
        return None
    conditions = [_account_col(acc.provider) == acc.id for acc in accounts]
    return or_(*conditions) if len(conditions) > 1 else conditions[0]


class EmailRepository:
    async def list_emails(
        self,
        db: AsyncSession,
        gmail_account_id: uuid.UUID,
        *,
        page: int = 1,
        per_page: int = 50,
        search: str | None = None,
        is_read: bool | None = None,
        is_starred: bool | None = None,
        is_inbox: bool | None = None,
        is_important: bool | None = None,
        label_id: str | None = None,
        category: str | None = None,
        sort_by: str = "newest",
        provider: Provider = "gmail",
    ) -> tuple[list[Email], int]:
        col = _account_col(provider)
        q = select(Email).where(col == gmail_account_id)

        if search:
            parsed = parse_query(search)
            clause = build_search_filter(parsed, gmail_account_id, provider=provider)
            if clause is not None:
                q = q.where(clause)
            # Explicit flag params from the API still override parsed operators
        if is_read is not None:
            q = q.where(Email.is_read == is_read)
        if is_starred is not None:
            q = q.where(Email.is_starred == is_starred)
        if is_inbox is not None:
            q = q.where(Email.is_inbox == is_inbox)
        if is_important is not None:
            q = q.where(Email.is_important == is_important)
        if label_id is not None:
            # System labels map to indexed boolean columns for consistency with
            # bulk actions (which update flags but not the JSON array).
            if label_id in _LABEL_FLAG_MAP:
                col, val = _LABEL_FLAG_MAP[label_id]
                q = q.where(col == val)
            else:
                q = q.where(cast(Email.label_ids, _JSONB).contains([label_id]))
        if category is not None and (cat_filter := CATEGORY_FILTERS.get(category)):
            q = q.where(cat_filter())

        count_q = select(func.count()).select_from(q.subquery())
        total = (await db.execute(count_q)).scalar_one()

        if sort_by == "oldest":
            order = Email.date.asc().nulls_last()
        else:
            order = Email.date.desc().nulls_last()
        q = q.order_by(order).offset((page - 1) * per_page).limit(per_page)
        rows = (await db.execute(q)).scalars().all()
        return list(rows), total

    async def get_by_id(
        self,
        db: AsyncSession,
        email_id: uuid.UUID,
        gmail_account_id: uuid.UUID,
        provider: Provider = "gmail",
    ) -> Email | None:
        col = _account_col(provider)
        q = select(Email).where(Email.id == email_id, col == gmail_account_id)
        return (await db.execute(q)).scalar_one_or_none()

    async def list_emails_multi(
        self,
        db: AsyncSession,
        accounts: list,
        *,
        page: int = 1,
        per_page: int = 50,
        search: str | None = None,
        is_read: bool | None = None,
        is_starred: bool | None = None,
        is_inbox: bool | None = None,
        is_important: bool | None = None,
        label_id: str | None = None,
        category: str | None = None,
        sort_by: str = "newest",
    ) -> tuple[list[Email], int]:
        cond = _multi_account_cond(accounts)
        if cond is None:
            return [], 0
        q = select(Email).where(cond)

        if search:
            from app.emails.search import build_search_filter, parse_query

            parsed = parse_query(search)
            # account cond is already applied; search filter adds field-level clauses
            clause = build_search_filter(
                parsed,
                accounts[0].id if accounts else uuid.UUID(int=0),
                provider=accounts[0].provider if accounts else "gmail",
            )
            if clause is not None:
                q = q.where(clause)
        if is_read is not None:
            q = q.where(Email.is_read == is_read)
        if is_starred is not None:
            q = q.where(Email.is_starred == is_starred)
        if is_inbox is not None:
            q = q.where(Email.is_inbox == is_inbox)
        if is_important is not None:
            q = q.where(Email.is_important == is_important)
        if label_id is not None:
            if label_id in _LABEL_FLAG_MAP:
                col, val = _LABEL_FLAG_MAP[label_id]
                q = q.where(col == val)
            else:
                q = q.where(cast(Email.label_ids, _JSONB).contains([label_id]))
        if category is not None and (cat_filter := CATEGORY_FILTERS.get(category)):
            q = q.where(cat_filter())

        count_q = select(func.count()).select_from(q.subquery())
        total = (await db.execute(count_q)).scalar_one()

        if sort_by == "oldest":
            order = Email.date.asc().nulls_last()
        else:
            order = Email.date.desc().nulls_last()
        q = q.order_by(order).offset((page - 1) * per_page).limit(per_page)
        rows = (await db.execute(q)).scalars().all()
        return list(rows), total

    async def get_stats_multi(
        self,
        db: AsyncSession,
        accounts: list,
    ) -> EmailStatsResponse:
        cond = _multi_account_cond(accounts)
        if cond is None:
            return EmailStatsResponse(
                total=0,
                unread=0,
                starred=0,
                inbox=0,
                important=0,
                promotions=0,
                social=0,
                updates=0,
                spam=0,
                trash=0,
                jobs=0,
                finance=0,
                travel=0,
                newsletters=0,
            )

        def _lbl(label: str):
            return cast(Email.label_ids, _JSONB).contains([label])

        q = select(
            func.count().label("total"),
            func.count().filter(Email.is_read == False).label("unread"),  # noqa: E712
            func.count().filter(Email.is_starred == True).label("starred"),  # noqa: E712
            func.count().filter(Email.is_inbox == True).label("inbox"),  # noqa: E712
            func.count().filter(Email.is_important == True).label("important"),  # noqa: E712
            func.count().filter(_lbl("CATEGORY_PROMOTIONS")).label("promotions"),
            func.count().filter(_lbl("CATEGORY_SOCIAL")).label("social"),
            func.count().filter(_lbl("CATEGORY_UPDATES")).label("updates"),
            func.count().filter(_lbl("SPAM") & ~_lbl("TRASH")).label("spam"),
            func.count().filter(_lbl("TRASH")).label("trash"),
            func.count().filter(CATEGORY_FILTERS["jobs"]()).label("jobs"),
            func.count().filter(CATEGORY_FILTERS["finance"]()).label("finance"),
            func.count().filter(CATEGORY_FILTERS["travel"]()).label("travel"),
            func.count().filter(CATEGORY_FILTERS["newsletters"]()).label("newsletters"),
        ).where(cond)
        row = (await db.execute(q)).one()
        return EmailStatsResponse(
            total=row.total,
            unread=row.unread,
            starred=row.starred,
            inbox=row.inbox,
            important=row.important,
            promotions=row.promotions,
            social=row.social,
            updates=row.updates,
            spam=row.spam,
            trash=row.trash,
            jobs=row.jobs,
            finance=row.finance,
            travel=row.travel,
            newsletters=row.newsletters,
        )

    async def get_by_id_any(
        self,
        db: AsyncSession,
        email_id: uuid.UUID,
        accounts: list,
    ) -> Email | None:
        cond = _multi_account_cond(accounts)
        if cond is None:
            return None
        q = select(Email).where(Email.id == email_id, cond)
        return (await db.execute(q)).scalar_one_or_none()

    async def get_by_ids_any(
        self,
        db: AsyncSession,
        email_ids: list[uuid.UUID],
        accounts: list,
    ) -> list[Email]:
        if not email_ids:
            return []
        cond = _multi_account_cond(accounts)
        if cond is None:
            return []
        q = select(Email).where(Email.id.in_(email_ids), cond)
        return list((await db.execute(q)).scalars().all())

    async def upsert_batch(self, db: AsyncSession, rows: list[dict]) -> int:
        """
        Insert or update a batch of email dicts.
        Conflict target: (gmail_account_id, gmail_message_id).
        Returns number of rows inserted/updated.
        """
        if not rows:
            return 0

        stmt = pg_insert(Email).values(rows)
        stmt = stmt.on_conflict_do_update(
            constraint="uq_emails_account_message",
            set_={
                "subject": stmt.excluded.subject,
                "sender_name": stmt.excluded.sender_name,
                "sender_email": stmt.excluded.sender_email,
                "recipients": stmt.excluded.recipients,
                "snippet": stmt.excluded.snippet,
                "label_ids": stmt.excluded.label_ids,
                "date": stmt.excluded.date,
                "is_read": stmt.excluded.is_read,
                "is_starred": stmt.excluded.is_starred,
                "is_inbox": stmt.excluded.is_inbox,
                "is_important": stmt.excluded.is_important,
                "history_id": stmt.excluded.history_id,
                "updated_at": stmt.excluded.updated_at,
            },
        )
        await db.execute(stmt)
        await db.commit()
        return len(rows)

    async def get_stats(
        self,
        db: AsyncSession,
        gmail_account_id: uuid.UUID,
        provider: Provider = "gmail",
    ) -> EmailStatsResponse:
        # Single-pass conditional aggregation: 14 serial queries → 1.
        def _lbl(label: str):
            return cast(Email.label_ids, _JSONB).contains([label])

        col = _account_col(provider)
        q = select(
            func.count().label("total"),
            func.count().filter(Email.is_read == False).label("unread"),  # noqa: E712
            func.count().filter(Email.is_starred == True).label("starred"),  # noqa: E712
            func.count().filter(Email.is_inbox == True).label("inbox"),  # noqa: E712
            func.count().filter(Email.is_important == True).label("important"),  # noqa: E712
            func.count().filter(_lbl("CATEGORY_PROMOTIONS")).label("promotions"),
            func.count().filter(_lbl("CATEGORY_SOCIAL")).label("social"),
            func.count().filter(_lbl("CATEGORY_UPDATES")).label("updates"),
            # Spam: in SPAM but NOT in TRASH (matches Gmail's own folder count behaviour)
            func.count().filter(_lbl("SPAM") & ~_lbl("TRASH")).label("spam"),
            func.count().filter(_lbl("TRASH")).label("trash"),
            func.count().filter(CATEGORY_FILTERS["jobs"]()).label("jobs"),
            func.count().filter(CATEGORY_FILTERS["finance"]()).label("finance"),
            func.count().filter(CATEGORY_FILTERS["travel"]()).label("travel"),
            func.count().filter(CATEGORY_FILTERS["newsletters"]()).label("newsletters"),
        ).where(col == gmail_account_id)
        row = (await db.execute(q)).one()
        return EmailStatsResponse(
            total=row.total,
            unread=row.unread,
            starred=row.starred,
            inbox=row.inbox,
            important=row.important,
            promotions=row.promotions,
            social=row.social,
            updates=row.updates,
            spam=row.spam,
            trash=row.trash,
            jobs=row.jobs,
            finance=row.finance,
            travel=row.travel,
            newsletters=row.newsletters,
        )

    async def get_existing_gmail_message_ids(
        self,
        db: AsyncSession,
        gmail_account_id: uuid.UUID,
    ) -> set[str]:
        """Return all gmail_message_ids already in the DB for this account."""
        q = select(Email.gmail_message_id).where(Email.gmail_account_id == gmail_account_id)
        result = await db.execute(q)
        return set(result.scalars().all())

    async def get_gmail_ids_with_spam_or_trash(
        self,
        db: AsyncSession,
        gmail_account_id: uuid.UUID,
    ) -> set[str]:
        """Return gmail_message_ids where DB label_ids contain SPAM or TRASH."""
        q = select(Email.gmail_message_id).where(
            Email.gmail_account_id == gmail_account_id,
            or_(
                Email.label_ids.contains(cast(["SPAM"], _JSONB)),
                Email.label_ids.contains(cast(["TRASH"], _JSONB)),
            ),
        )
        result = await db.execute(q)
        return set(result.scalars().all())

    async def get_existing_in_set(
        self,
        db: AsyncSession,
        gmail_account_id: uuid.UUID,
        gmail_message_ids: set[str],
    ) -> set[str]:
        """Return the subset of gmail_message_ids that exist in the DB for this account."""
        if not gmail_message_ids:
            return set()
        q = select(Email.gmail_message_id).where(
            Email.gmail_account_id == gmail_account_id,
            Email.gmail_message_id.in_(list(gmail_message_ids)),
        )
        result = await db.execute(q)
        return set(result.scalars().all())

    async def get_existing_provider_message_ids(
        self,
        db: AsyncSession,
        account_id: uuid.UUID,
        provider: Provider = "gmail",
    ) -> set[str]:
        """Return all provider message IDs already in the DB for this account."""
        col = _account_col(provider)
        q = select(Email.gmail_message_id).where(col == account_id)
        result = await db.execute(q)
        return set(result.scalars().all())

    async def get_gmail_ids_by_uuids(
        self,
        db: AsyncSession,
        email_ids: list[uuid.UUID],
        gmail_account_id: uuid.UUID,
        provider: Provider = "gmail",
    ) -> list[str]:
        """Return provider message IDs for a list of email UUIDs."""
        if not email_ids:
            return []
        col = _account_col(provider)
        q = select(Email.gmail_message_id).where(
            Email.id.in_(email_ids),
            col == gmail_account_id,
        )
        result = await db.execute(q)
        return list(result.scalars().all())

    async def get_gmail_id_uuid_pairs(
        self,
        db: AsyncSession,
        email_ids: list[uuid.UUID],
        account_id: uuid.UUID,
        provider: Provider = "gmail",
    ) -> list[tuple[uuid.UUID, str]]:
        """Return (email_uuid, provider_message_id) pairs for partial-failure tracking."""
        if not email_ids:
            return []
        col = _account_col(provider)
        q = select(Email.id, Email.gmail_message_id).where(
            Email.id.in_(email_ids),
            col == account_id,
        )
        result = await db.execute(q)
        return [(row[0], row[1]) for row in result.all()]

    async def bulk_update(
        self,
        db: AsyncSession,
        email_ids: list[uuid.UUID],
        gmail_account_id: uuid.UUID,
        provider: Provider = "gmail",
        **fields,
    ) -> int:
        if not email_ids:
            return 0
        col = _account_col(provider)
        stmt = (
            update(Email).where(Email.id.in_(email_ids), col == gmail_account_id).values(**fields)
        )
        await db.execute(stmt)
        await db.commit()
        return len(email_ids)

    async def bulk_update_labels(
        self,
        db: AsyncSession,
        email_ids: list[uuid.UUID],
        gmail_account_id: uuid.UUID,
        flag_updates: dict,
        add_labels: list[str],
        remove_labels: list[str],
        provider: Provider = "gmail",
    ) -> int:
        """
        Update boolean flag columns AND the label_ids JSON array in one statement.
        Keeps the DB consistent with what the Gmail API confirmed.
        """
        if not email_ids:
            return 0

        col = _account_col(provider)

        # Build up a JSONB expression starting from the current label_ids column.
        # Remove labels first, then add new ones.
        label_expr = cast(Email.label_ids, _JSONB)

        for lbl in remove_labels:
            # Cast path as jsonpath literal — SQLAlchemy binds plain strings as
            # text, which PostgreSQL won't implicitly cast to jsonpath in a
            # function call. literal_column renders directly in SQL (safe because
            # lbl comes from GMAIL_LABEL_MAP constants, never user input).
            path_literal = literal_column(f"'$[*] ? (@ != \"{lbl}\")'::jsonpath")
            label_expr = func.jsonb_path_query_array(label_expr, path_literal)

        for lbl in add_labels:
            lbl_array = cast(literal(f'["{lbl}"]'), _JSONB)
            # Only append if not already present
            label_expr = case(
                (cast(Email.label_ids, _JSONB).contains(lbl_array), label_expr),
                else_=label_expr.concat(lbl_array),
            )

        stmt = (
            update(Email)
            .where(Email.id.in_(email_ids), col == gmail_account_id)
            .values(label_ids=label_expr, **flag_updates)
        )
        await db.execute(stmt)
        await db.commit()
        return len(email_ids)

    async def delete_batch(
        self,
        db: AsyncSession,
        email_ids: list[uuid.UUID],
        gmail_account_id: uuid.UUID,
        provider: Provider = "gmail",
    ) -> int:
        from sqlalchemy import delete as sa_delete

        if not email_ids:
            return 0
        col = _account_col(provider)
        stmt = sa_delete(Email).where(
            Email.id.in_(email_ids),
            col == gmail_account_id,
        )
        result = await db.execute(stmt)
        await db.commit()
        return result.rowcount

    async def delete_by_gmail_ids(
        self,
        db: AsyncSession,
        gmail_ids: list[str],
        gmail_account_id: uuid.UUID,
    ) -> int:
        """Delete emails by Gmail message ID (used by incremental sync)."""
        from sqlalchemy import delete as sa_delete

        if not gmail_ids:
            return 0
        stmt = sa_delete(Email).where(
            Email.gmail_message_id.in_(gmail_ids),
            Email.gmail_account_id == gmail_account_id,
        )
        result = await db.execute(stmt)
        await db.commit()
        return result.rowcount

    async def delete_by_provider_ids(
        self,
        db: AsyncSession,
        provider_ids: list[str],
        account_id: uuid.UUID,
        provider: Provider = "gmail",
    ) -> int:
        """Delete emails by provider message ID (used by incremental sync)."""
        from sqlalchemy import delete as sa_delete

        if not provider_ids:
            return 0
        col = _account_col(provider)
        stmt = sa_delete(Email).where(
            Email.gmail_message_id.in_(provider_ids),
            col == account_id,
        )
        result = await db.execute(stmt)
        await db.commit()
        return result.rowcount

    async def upsert_batch_outlook(self, db: AsyncSession, rows: list[dict]) -> int:
        """
        Insert or update Outlook emails.
        Conflict target: (outlook_account_id, gmail_message_id).
        """
        if not rows:
            return 0

        stmt = pg_insert(Email).values(rows)
        stmt = stmt.on_conflict_do_update(
            constraint="uq_emails_outlook_account_message",
            set_={
                "subject": stmt.excluded.subject,
                "sender_name": stmt.excluded.sender_name,
                "sender_email": stmt.excluded.sender_email,
                "recipients": stmt.excluded.recipients,
                "snippet": stmt.excluded.snippet,
                "label_ids": stmt.excluded.label_ids,
                "date": stmt.excluded.date,
                "is_read": stmt.excluded.is_read,
                "is_starred": stmt.excluded.is_starred,
                "is_inbox": stmt.excluded.is_inbox,
                "is_important": stmt.excluded.is_important,
                "history_id": stmt.excluded.history_id,
                "updated_at": stmt.excluded.updated_at,
            },
        )
        await db.execute(stmt)
        await db.commit()
        return len(rows)


class SyncJobRepository:
    async def create(
        self, db: AsyncSession, gmail_account_id: uuid.UUID, sync_type: str = "full"
    ) -> SyncJob:
        job = SyncJob(gmail_account_id=gmail_account_id, sync_type=sync_type, status="pending")
        db.add(job)
        await db.commit()
        await db.refresh(job)
        return job

    async def create_outlook(
        self, db: AsyncSession, outlook_account_id: uuid.UUID, sync_type: str = "full"
    ) -> SyncJob:
        job = SyncJob(outlook_account_id=outlook_account_id, sync_type=sync_type, status="pending")
        db.add(job)
        await db.commit()
        await db.refresh(job)
        return job

    async def get_by_id(self, db: AsyncSession, job_id: uuid.UUID) -> SyncJob | None:
        q = select(SyncJob).where(SyncJob.id == job_id)
        return (await db.execute(q)).scalar_one_or_none()

    async def get_latest_for_account(
        self, db: AsyncSession, gmail_account_id: uuid.UUID
    ) -> SyncJob | None:
        q = (
            select(SyncJob)
            .where(SyncJob.gmail_account_id == gmail_account_id)
            .order_by(SyncJob.created_at.desc())
            .limit(1)
        )
        return (await db.execute(q)).scalar_one_or_none()

    async def get_latest_for_outlook_account(
        self, db: AsyncSession, outlook_account_id: uuid.UUID
    ) -> SyncJob | None:
        q = (
            select(SyncJob)
            .where(SyncJob.outlook_account_id == outlook_account_id)
            .order_by(SyncJob.created_at.desc())
            .limit(1)
        )
        return (await db.execute(q)).scalar_one_or_none()

    async def get_running_for_account(
        self, db: AsyncSession, gmail_account_id: uuid.UUID
    ) -> SyncJob | None:
        q = (
            select(SyncJob)
            .where(
                SyncJob.gmail_account_id == gmail_account_id,
                SyncJob.status.in_(["pending", "running"]),
            )
            .order_by(SyncJob.created_at.desc())
            .limit(1)
        )
        return (await db.execute(q)).scalar_one_or_none()

    async def get_running_for_outlook_account(
        self, db: AsyncSession, outlook_account_id: uuid.UUID
    ) -> SyncJob | None:
        q = (
            select(SyncJob)
            .where(
                SyncJob.outlook_account_id == outlook_account_id,
                SyncJob.status.in_(["pending", "running"]),
            )
            .order_by(SyncJob.created_at.desc())
            .limit(1)
        )
        return (await db.execute(q)).scalar_one_or_none()

    async def update_status(
        self,
        db: AsyncSession,
        job_id: uuid.UUID,
        *,
        status: str,
        total_messages: int | None = None,
        processed_messages: int | None = None,
        error_message: str | None = None,
        started_at: int | None = None,
        completed_at: int | None = None,
    ) -> None:
        values: dict = {"status": status}
        if total_messages is not None:
            values["total_messages"] = total_messages
        if processed_messages is not None:
            values["processed_messages"] = processed_messages
        if error_message is not None:
            values["error_message"] = error_message
        if started_at is not None:
            values["started_at"] = started_at
        if completed_at is not None:
            values["completed_at"] = completed_at

        await db.execute(update(SyncJob).where(SyncJob.id == job_id).values(**values))
        await db.commit()


email_repo = EmailRepository()
sync_job_repo = SyncJobRepository()
