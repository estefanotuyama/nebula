from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

SourceScope = Literal["study", "topic"]


class Schema(BaseModel):
    model_config = ConfigDict(extra="forbid")


class SourceUploadReceipt(Schema):
    source_id: UUID
    study_id: UUID
    filename: str
    status: Literal["uploaded", "parsing", "ready", "failed"]
    scope: SourceScope


class SourcePageView(Schema):
    number: int = Field(ge=1)
    title: str | None
    text: str
    notes: str | None
    token_count: int = Field(ge=0)


class SourceReadResult(Schema):
    kind: Literal["source_pages"] = "source_pages"
    source_id: UUID
    filename: str
    page_count: int = Field(ge=0)
    pages: tuple[SourcePageView, ...]
    missing_pages: tuple[int, ...] = ()


class SourceAttachReceipt(Schema):
    kind: Literal["source_attached"] = "source_attached"
    source_id: UUID
    topic_id: UUID


class SourceReadError(Schema):
    kind: Literal["tool_error"] = "tool_error"
    code: str
    message: str
    detail: object | None = None
    retryable: Literal[False] = False


class SoftDeleteReceipt(Schema):
    id: UUID
    deleted: bool
    scope: SourceScope
