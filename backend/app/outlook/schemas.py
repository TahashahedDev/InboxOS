from __future__ import annotations

from pydantic import BaseModel


class FolderOut(BaseModel):
    id: str
    name: str
    type: str
    total_item_count: int | None = None


class CreateFolderRequest(BaseModel):
    name: str


class RenameFolderRequest(BaseModel):
    name: str
