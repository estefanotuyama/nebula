import json
from typing import Annotated, Literal, cast
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.runs.models import RunEvent

PROTOCOL_VERSION = 2

ReplayableEventKind = Literal[
    "run.started",
    "run.completed",
    "run.failed",
    "chat.message",
    "canvas.patch",
    "canvas.job",
    "interaction.recorded",
    "plan.updated",
    "coverage.updated",
    "memory.updated",
    "study.updated",
    "study.compacted",
    "source.status",
    "topic.updated",
]


class EventSchema(BaseModel):
    model_config = ConfigDict(extra="forbid", json_schema_serialization_defaults_required=True)


class DurableEvent(EventSchema):
    protocol_version: Literal[2] = PROTOCOL_VERSION
    event_seq: int = Field(ge=1)
    kind: ReplayableEventKind
    payload: dict[str, object]


class ChatDeltaPayload(EventSchema):
    run_id: UUID
    offset: int = Field(ge=1)
    text: str = Field(min_length=1)


class ChatDeltaEvent(EventSchema):
    protocol_version: Literal[2] = PROTOCOL_VERSION
    kind: Literal["chat.delta"] = "chat.delta"
    payload: ChatDeltaPayload


class ChatSyncPayload(EventSchema):
    run_id: UUID
    text: str
    through_offset: int = Field(ge=0)


class ChatSyncEvent(EventSchema):
    protocol_version: Literal[2] = PROTOCOL_VERSION
    kind: Literal["chat.sync"] = "chat.sync"
    payload: ChatSyncPayload


class HeartbeatEvent(EventSchema):
    protocol_version: Literal[2] = PROTOCOL_VERSION
    kind: Literal["heartbeat"] = "heartbeat"
    payload: dict[str, object] = Field(default_factory=dict)


class StreamResetPayload(EventSchema):
    reason: Literal["cursor_below_retention"]
    minimum_cursor: int = Field(ge=0)


class StreamResetEvent(EventSchema):
    protocol_version: Literal[2] = PROTOCOL_VERSION
    kind: Literal["stream.reset"] = "stream.reset"
    payload: StreamResetPayload


class StreamErrorPayload(EventSchema):
    code: str
    message: str
    retryable: bool


class StreamErrorEvent(EventSchema):
    protocol_version: Literal[2] = PROTOCOL_VERSION
    kind: Literal["error"] = "error"
    payload: StreamErrorPayload


StudyStreamEvent = Annotated[
    DurableEvent | ChatDeltaEvent | ChatSyncEvent | HeartbeatEvent | StreamResetEvent | StreamErrorEvent,
    Field(discriminator="kind"),
]


def durable_event(row: RunEvent) -> DurableEvent:
    return DurableEvent(
        event_seq=row.event_seq,
        kind=cast(ReplayableEventKind, row.kind),
        payload=row.payload,
    )


def encode_sse(event: StudyStreamEvent) -> str:
    lines: list[str] = []
    if isinstance(event, DurableEvent):
        lines.append(f"id: {event.event_seq}")
    lines.extend(
        (
            f"event: {event.kind}",
            f"data: {json.dumps(event.model_dump(mode='json'), separators=(',', ':'))}",
            "",
            "",
        )
    )
    return "\n".join(lines)
