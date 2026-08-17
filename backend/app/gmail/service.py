from __future__ import annotations

import uuid

import structlog
from sqlalchemy import cast, func, select
from sqlalchemy.dialects.postgresql import JSONB as _JSONB
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.models import GmailAccount
from app.auth.service import auth_service
from app.emails.models import Email
from app.gmail.schemas import GmailProfileOut, LabelCreateRequest, LabelOut, LabelUpdateRequest
from app.providers.gmail.provider import GmailProvider

logger = structlog.get_logger(__name__)


class GmailService:
    async def get_profile(self, db: AsyncSession, gmail_account: GmailAccount) -> GmailProfileOut:
        credentials = await auth_service.get_valid_credentials(db, gmail_account)
        provider = GmailProvider(credentials)
        raw = await provider.get_profile()
        return GmailProfileOut(
            email_address=raw["emailAddress"],
            messages_total=raw.get("messagesTotal", 0),
            threads_total=raw.get("threadsTotal", 0),
            history_id=raw.get("historyId", ""),
        )

    async def _label_counts(
        self, db: AsyncSession, gmail_account_id: uuid.UUID, label_ids: list[str]
    ) -> dict[str, int]:
        """Return {label_id: count} for a list of label IDs, from the local DB."""
        if not label_ids:
            return {}
        counts: dict[str, int] = {}
        for label_id in label_ids:
            q = select(func.count()).where(
                Email.gmail_account_id == gmail_account_id,
                cast(Email.label_ids, _JSONB).contains([label_id]),
            )
            counts[label_id] = (await db.execute(q)).scalar_one()
        return counts

    async def list_labels(self, db: AsyncSession, gmail_account: GmailAccount) -> list[LabelOut]:
        credentials = await auth_service.get_valid_credentials(db, gmail_account)
        provider = GmailProvider(credentials)
        labels = await provider.list_labels()

        # Batch count queries for all labels
        all_ids = [lbl.id for lbl in labels]
        counts = await self._label_counts(db, gmail_account.id, all_ids)

        return [
            LabelOut(
                id=lbl.id,
                name=lbl.name,
                type=lbl.type,
                color=lbl.color,
                count=counts.get(lbl.id, 0),
            )
            for lbl in labels
        ]

    async def create_label(
        self,
        db: AsyncSession,
        gmail_account: GmailAccount,
        req: LabelCreateRequest,
    ) -> LabelOut:
        credentials = await auth_service.get_valid_credentials(db, gmail_account)
        provider = GmailProvider(credentials)
        raw = await provider.create_label(
            name=req.name,
            background_color=req.background_color,
            text_color=req.text_color,
        )
        return LabelOut(
            id=raw["id"],
            name=raw["name"],
            type=raw.get("type", "user").lower(),
            color=raw.get("color"),
            count=0,
        )

    async def update_label(
        self,
        db: AsyncSession,
        gmail_account: GmailAccount,
        label_id: str,
        req: LabelUpdateRequest,
    ) -> LabelOut:
        credentials = await auth_service.get_valid_credentials(db, gmail_account)
        provider = GmailProvider(credentials)
        raw = await provider.update_label(
            label_id=label_id,
            name=req.name,
            background_color=req.background_color,
            text_color=req.text_color,
        )
        counts = await self._label_counts(db, gmail_account.id, [label_id])
        return LabelOut(
            id=raw.get("id", label_id),
            name=raw.get("name", ""),
            type=raw.get("type", "user").lower(),
            color=raw.get("color"),
            count=counts.get(label_id, 0),
        )

    async def delete_label(
        self, db: AsyncSession, gmail_account: GmailAccount, label_id: str
    ) -> None:
        credentials = await auth_service.get_valid_credentials(db, gmail_account)
        provider = GmailProvider(credentials)
        await provider.delete_label(label_id)


gmail_service = GmailService()
