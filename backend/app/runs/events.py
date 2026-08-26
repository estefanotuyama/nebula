import json
from typing import Annotated, Literal, cast
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.canvas.schemas import redacted_block_payload
from app.runs.models import RunEvent

PROTOCOL_VERSION = 2
RunPhase = Literal["awaiting", "thinking", "tool", "responding"]

ReplayableEventKind = Literal[
    "run.started",
    "run.completed",
    "run.failed",
    "tool.activity",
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


class ToolActivityPayload(EventSchema):
    run_id: UUID
    tool_name: str = Field(min_length=1)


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
    phase: RunPhase


class ChatSyncEvent(EventSchema):
    protocol_version: Literal[2] = PROTOCOL_VERSION
    kind: Literal["chat.sync"] = "chat.sync"
    payload: ChatSyncPayload


class RunPhasePayload(EventSchema):
    run_id: UUID
    phase: RunPhase


class RunPhaseEvent(EventSchema):
    protocol_version: Literal[2] = PROTOCOL_VERSION
    kind: Literal["run.phase"] = "run.phase"
    payload: RunPhasePayload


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
    DurableEvent
    | ChatDeltaEvent
    | ChatSyncEvent
    | RunPhaseEvent
    | HeartbeatEvent
    | StreamResetEvent
    | StreamErrorEvent,
    Field(discriminator="kind"),
]


def durable_event(row: RunEvent) -> DurableEvent:
    return DurableEvent(
        event_seq=row.event_seq,
        kind=cast(ReplayableEventKind, row.kind),
        payload=_client_payload(row.kind, row.payload),
    )


# §4.2 keeps every committed patch in run_events so replay is the audit trail, so the answer key is
# dropped where the event leaves the server rather than where it is written. Redacting at write would
# both hollow out the audit trail and leave every already-stored patch leaking.
def _client_payload(kind: str, payload: dict[str, object]) -> dict[str, object]:
    if kind != "canvas.patch":
        return payload
    operations = payload.get("operations")
    if not isinstance(operations, list):
        return payload
    return {**payload, "operations": [_redacted_operation(operation) for operation in operations]}


def _redacted_operation(operation: object) -> object:
    if not isinstance(operation, dict):
        return operation
    redacted = dict(cast(dict[str, object], operation))
    block = redacted.get("block")
    if isinstance(block, dict):
        redacted["block"] = _redacted_block(cast(dict[str, object], block))
    blocks = redacted.get("blocks")
    if isinstance(blocks, list):
        redacted["blocks"] = [
            _redacted_block(cast(dict[str, object], item)) if isinstance(item, dict) else item
            for item in cast(list[object], blocks)
        ]
    return redacted


def _redacted_block(block: dict[str, object]) -> dict[str, object]:
    block_type = block.get("type")
    payload = block.get("payload")
    if not isinstance(block_type, str) or not isinstance(payload, dict):
        return block
    return {**block, "payload": redacted_block_payload(block_type, cast(dict[str, object], payload))}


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
