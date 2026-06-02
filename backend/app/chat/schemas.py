from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class ChatMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str


class ChatBlockContext(BaseModel):
    id: str | None = None
    type: str


def _validate_title(value: str | None) -> str | None:
    if value is not None and not value.strip():
        raise ValueError("Chat title cannot be empty")
    return value


class ChatRequest(BaseModel):
    message: str
    history: list[ChatMessage] = Field(default_factory=list)
    block_id: str | None = None

    @field_validator("message")
    @classmethod
    def message_not_empty(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("Message cannot be empty")
        return v


class ChatSessionCreate(BaseModel):
    title: str | None = None
    block_context: ChatBlockContext | None = None
    messages: list[ChatMessage] = Field(default_factory=list)

    @field_validator("title")
    @classmethod
    def title_not_empty(cls, v: str | None) -> str | None:
        return _validate_title(v)


class ChatSessionUpdate(BaseModel):
    title: str | None = None
    block_context: ChatBlockContext | None = None
    messages: list[ChatMessage] | None = None

    @field_validator("title")
    @classmethod
    def title_not_empty(cls, v: str | None) -> str | None:
        return _validate_title(v)


class ChatSessionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    study_id: uuid.UUID
    title: str
    block_context: ChatBlockContext | None
    messages: list[ChatMessage]
    created_at: datetime
    updated_at: datetime
