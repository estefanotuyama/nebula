from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, field_validator

from app.learn.schemas import StudyOutline


class StudyListItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    title: str | None
    summary: str | None
    status: str
    language: str
    source_filename: str | None
    total_slides: int | None
    created_at: datetime


class StudyDetail(StudyListItem):
    blocks: Any | None
    source_file_url: str | None
    generated_at: datetime | None
    updated_at: datetime


class FolderPathItem(BaseModel):
    id: uuid.UUID
    name: str


class StudyCreateResponse(BaseModel):
    study_id: uuid.UUID
    status: str


class TopicTranscriptMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str


class StudyFromTopicCreate(BaseModel):
    transcript: list[TopicTranscriptMessage]
    language: str = "en"
    folder_id: uuid.UUID | None = None
    outline: StudyOutline | None = None


class StudyUpdate(BaseModel):
    title: str | None = None
    language: str | None = None
    # None means "don't update" — there is no way to move a study to the root
    # (folder_id=null) via this field without a breaking schema change.
    folder_id: uuid.UUID | None = None

    @field_validator("title")
    @classmethod
    def title_not_empty(cls, v: str | None) -> str | None:
        if v is not None and not v.strip():
            raise ValueError("Study title cannot be empty")
        return v

    @field_validator("language")
    @classmethod
    def language_not_empty(cls, v: str | None) -> str | None:
        if v is not None and not v.strip():
            raise ValueError("Study language cannot be empty")
        return v
