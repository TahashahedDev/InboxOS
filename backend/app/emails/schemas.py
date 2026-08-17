from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, field_validator, model_validator

BulkAction = Literal[
    "archive",
    "unarchive",
    "trash",
    "delete",
    "mark_read",
    "mark_unread",
    "star",
    "unstar",
    "spam",
    "not_spam",
    "apply_label",
    "remove_label",
]


class BulkActionRequest(BaseModel):
    email_ids: list[str]
    action: BulkAction
    label_id: str | None = None  # required for apply_label / remove_label


class BulkActionResponse(BaseModel):
    affected: int
    action: str
    failed: int = 0


class EmailOut(BaseModel):
    id: str
    gmail_message_id: str
    thread_id: str
    subject: str | None
    sender_name: str | None
    sender_email: str | None
    recipients: list[str]
    snippet: str
    label_ids: list[str]
    date: int | None  # Unix ms
    is_read: bool
    is_starred: bool
    is_inbox: bool
    is_important: bool
    gmail_account_id: str | None = None
    outlook_account_id: str | None = None
    provider: Literal["gmail", "outlook"] | None = None

    model_config = {"from_attributes": True}

    @field_validator("id", "gmail_account_id", "outlook_account_id", mode="before")
    @classmethod
    def uuid_to_str(cls, v: object) -> str | None:
        return str(v) if v is not None else None

    @model_validator(mode="after")
    def derive_provider(self) -> EmailOut:
        if self.provider is None:
            self.provider = "outlook" if self.outlook_account_id else "gmail"
        return self


class EmailListResponse(BaseModel):
    emails: list[EmailOut]
    total: int
    page: int
    per_page: int
    pages: int


class AttachmentInfo(BaseModel):
    id: str
    name: str
    mime_type: str
    size: int


class EmailBodyResponse(BaseModel):
    id: str
    gmail_message_id: str
    thread_id: str
    subject: str | None
    sender_name: str | None
    sender_email: str | None
    reply_to: str | None
    to: list[str]
    cc: list[str]
    date: int | None
    label_ids: list[str]
    snippet: str
    body_html: str | None
    body_text: str | None
    attachments: list[AttachmentInfo]
    is_read: bool
    is_starred: bool
    is_inbox: bool
    is_important: bool
    # RFC 2822 Message-ID header for correct In-Reply-To threading
    message_id_header: str | None = None


class ThreadMessageOut(BaseModel):
    gmail_message_id: str
    thread_id: str
    subject: str | None
    sender_name: str | None
    sender_email: str | None
    date: int | None
    snippet: str
    body_html: str | None
    body_text: str | None
    label_ids: list[str]
    is_read: bool


class ThreadResponse(BaseModel):
    thread_id: str
    messages: list[ThreadMessageOut]


class SendEmailRequest(BaseModel):
    to: list[str]
    subject: str
    body: str
    cc: list[str] = []
    bcc: list[str] = []
    in_reply_to: str | None = None  # Message-ID header of the email being replied to
    thread_id: str | None = None  # Gmail thread ID for threading


class SendEmailResponse(BaseModel):
    id: str
    thread_id: str
    label_ids: list[str]


class EmailStatsResponse(BaseModel):
    total: int
    unread: int
    starred: int
    inbox: int
    important: int
    promotions: int
    social: int
    updates: int
    spam: int
    trash: int
    # Smart categories (heuristic classification)
    jobs: int = 0
    finance: int = 0
    travel: int = 0
    newsletters: int = 0
