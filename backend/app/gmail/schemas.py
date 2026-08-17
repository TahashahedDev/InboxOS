from pydantic import BaseModel


class GmailProfileOut(BaseModel):
    email_address: str
    messages_total: int
    threads_total: int
    history_id: str


class LabelOut(BaseModel):
    id: str
    name: str
    type: str  # "system" | "user"
    color: dict | None = None  # {"backgroundColor": "#...", "textColor": "#..."}
    count: int = 0  # emails in local DB with this label


class LabelCreateRequest(BaseModel):
    name: str
    background_color: str | None = None  # hex e.g. "#4986e7"
    text_color: str | None = None  # hex e.g. "#ffffff"


class LabelUpdateRequest(BaseModel):
    name: str | None = None
    background_color: str | None = None
    text_color: str | None = None
