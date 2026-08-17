from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin


class Rule(Base, TimestampMixin):
    """
    An automation rule: IF (conditions) THEN (actions).

    conditions — JSON array of condition objects:
        {"field": "sender", "operator": "contains", "value": "newsletter"}

    actions — JSON array of action objects:
        {"type": "archive"} | {"type": "label", "params": {"label_id": "CATEGORY_PROMOTIONS"}}

    match_mode: "all" → ALL conditions must match; "any" → ANY condition matches.
    """

    __tablename__ = "rules"
    __table_args__ = (Index("ix_rules_account_enabled", "gmail_account_id", "is_enabled"),)

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    gmail_account_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("gmail_accounts.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    is_enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    match_mode: Mapped[str] = mapped_column(String(10), default="all", nullable=False)
    conditions: Mapped[list] = mapped_column(JSON, nullable=False)
    actions: Mapped[list] = mapped_column(JSON, nullable=False)
    priority: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    run_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    last_run_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    gmail_account: Mapped[GmailAccount] = relationship(  # noqa: F821
        back_populates="rules"
    )
