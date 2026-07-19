from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

MessageContent = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=20_000)]
RunStatus = Literal["queued", "running", "cancel_requested", "completed", "failed", "cancelled"]


class Schema(BaseModel):
    model_config = ConfigDict(extra="forbid")


class SendMessageCommand(Schema):
    content: MessageContent
    pinned_block_id: UUID | None = None
    client_message_id: UUID


class MessageReceipt(Schema):
    study_id: UUID
    message_id: UUID
    message_seq: int = Field(ge=1)
    run_id: UUID
    run_seq: int = Field(ge=1)


class CancelRunReceipt(Schema):
    run_id: UUID
    status: RunStatus
