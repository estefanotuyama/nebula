from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

MessageContent = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=20_000)]
RunStatus = Literal["queued", "running", "cancel_requested", "completed", "failed", "cancelled"]
InteractionKind = Literal["quiz_answer", "predict_reveal_flip"]


class Schema(BaseModel):
    model_config = ConfigDict(extra="forbid")


class SendMessageCommand(Schema):
    content: MessageContent
    pinned_block_id: UUID | None = None
    source_ids: tuple[UUID, ...] = ()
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


class QuizAnswerPayload(Schema):
    answer: MessageContent


class PredictRevealFlipPayload(Schema):
    pass


class QuizAnswerCommand(Schema):
    event_id: UUID
    block_id: UUID
    block_revision: int = Field(ge=1)
    kind: Literal["quiz_answer"]
    payload: QuizAnswerPayload


class PredictRevealFlipCommand(Schema):
    event_id: UUID
    block_id: UUID
    block_revision: int = Field(ge=1)
    kind: Literal["predict_reveal_flip"]
    payload: PredictRevealFlipPayload


SubmitInteractionCommand = Annotated[
    QuizAnswerCommand | PredictRevealFlipCommand,
    Field(discriminator="kind"),
]


class InteractionReceipt(Schema):
    study_id: UUID
    event_id: UUID
    block_id: UUID
    block_revision: int = Field(ge=1)
    kind: InteractionKind
    delivery: Literal["queued", "immediate"]
    state: dict[str, object]
    run_id: UUID | None
