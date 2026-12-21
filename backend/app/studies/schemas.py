from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app.sources.schemas import SourceScope

StudyTitle = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]


class Schema(BaseModel):
    model_config = ConfigDict(extra="forbid")


class MessageAttachmentView(Schema):
    id: UUID
    filename: str
    removed: bool


class StudyMessageView(Schema):
    id: UUID
    seq: int = Field(ge=1)
    run_id: UUID | None
    role: Literal["user", "assistant"]
    content: str
    pinned_block_id: UUID | None
    attachments: tuple[MessageAttachmentView, ...] = ()
    created_at: datetime


class CanvasBlockView(Schema):
    id: UUID
    position: int = Field(ge=0)
    type: str
    revision: int = Field(ge=1)
    status: Literal["active", "pending", "degraded", "failed"]
    semantic_label: str
    payload: dict[str, object]
    source_refs: tuple[dict[str, object], ...] = ()
    degraded_from: str | None


class InteractionProjection(Schema):
    event_id: UUID
    block_id: UUID
    block_revision: int = Field(ge=1)
    kind: str
    state: dict[str, object]


class RunView(Schema):
    id: UUID
    run_seq: int = Field(ge=1)
    trigger: Literal["message", "interaction", "lesson_start", "work_settled"]
    status: Literal["queued", "running", "cancel_requested"]
    started_at: datetime | None


class RunErrorView(Schema):
    run_id: UUID
    code: str
    message: str


class PartialChatView(Schema):
    run_id: UUID
    text: str
    through_offset: int = Field(ge=0)
    phase: Literal["awaiting", "thinking", "tool", "responding"]


class ToolActivityStepView(Schema):
    event_seq: int = Field(ge=1)
    tool_name: str


class RunToolActivityView(Schema):
    run_id: UUID
    steps: tuple[ToolActivityStepView, ...]


class PendingJobView(Schema):
    id: UUID
    block_id: UUID
    expected_block_revision: int = Field(ge=1)
    status: Literal["queued", "running"]


class ActionChipView(Schema):
    kind: str
    label: str
    target_id: UUID


class TopicStripView(Schema):
    id: UUID
    name: str
    goal: str
    current_plan_item_id: UUID | None
    current_item_title: str | None
    current_item_covered: bool = False
    covered_item_count: int = Field(ge=0)
    plan_item_count: int = Field(ge=0)


class SourceStatusView(Schema):
    id: UUID
    filename: str
    status: Literal["uploaded", "parsing", "ready", "failed"]
    error_code: str | None
    page_count: int | None
    scope: SourceScope


class StudyRestore(Schema):
    id: UUID
    title: str
    language: str
    canvas_version: int = Field(ge=0)
    messages: tuple[StudyMessageView, ...]
    blocks: tuple[CanvasBlockView, ...]
    interactions: tuple[InteractionProjection, ...]
    active_run: RunView | None
    queued_runs: tuple[RunView, ...]
    run_error: RunErrorView | None
    partial_chat: PartialChatView | None
    tool_activity: tuple[RunToolActivityView, ...]
    pending_jobs: tuple[PendingJobView, ...]
    action_chips: tuple[ActionChipView, ...]
    topic: TopicStripView | None
    sources: tuple[SourceStatusView, ...]
    stream_cursor: int = Field(ge=0)


class RenameStudyCommand(Schema):
    title: StudyTitle


class StudyTitleReceipt(Schema):
    id: UUID
    title: str


class SoftDeleteReceipt(Schema):
    id: UUID
    deleted: bool
