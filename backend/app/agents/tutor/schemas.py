from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from app.canvas.schemas import (
    CalloutBlock,
    CodeBlock,
    FormulaBlock,
    KeyPointsBlock,
    QuizBlock,
    TableBlock,
    TextBlock,
)
from app.memory.schemas import MemoryBasis, MemoryKind, MemoryScope
from app.plans.schemas import CoverageState, TopicCreateRequest

NonEmptyText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
MemoryReference = Annotated[
    str,
    StringConstraints(strip_whitespace=True, pattern=r"^[UT][1-9][0-9]*$"),
]


class TutorSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")


QuickBlock = Annotated[
    TextBlock | CalloutBlock | FormulaBlock | CodeBlock | TableBlock | QuizBlock | KeyPointsBlock,
    Field(discriminator="type"),
]


class CanvasBlockView(TutorSchema):
    id: UUID
    position: int = Field(ge=0)
    type: str
    revision: int = Field(ge=1)
    status: str
    semantic_label: str
    payload: dict[str, object]
    source_refs: tuple[dict[str, object], ...]


class InspectCanvasArgs(TutorSchema):
    block_ids: tuple[UUID, ...]

    @model_validator(mode="after")
    def cap_block_ids(self) -> "InspectCanvasArgs":
        if len(self.block_ids) > 10:
            raise ValueError("inspect_canvas accepts at most ten block ids")
        return self


class CanvasInspection(TutorSchema):
    kind: Literal["canvas_inspection"] = "canvas_inspection"
    blocks: tuple[CanvasBlockView, ...]


class CanvasRevisionPreview(TutorSchema):
    kind: Literal["canvas_revision_preview"] = "canvas_revision_preview"
    requested_block_ids: tuple[UUID, ...]
    blocks: tuple[CanvasBlockView, ...]
    mutation: Literal["none"] = "none"


class CanvasInspectionError(TutorSchema):
    kind: Literal["tool_error"] = "tool_error"
    code: str
    message: str
    detail: object | None
    retryable: Literal[False] = False


class RememberNoteArgs(TutorSchema):
    scope: MemoryScope
    kind: MemoryKind
    concept_key: NonEmptyText
    observation: NonEmptyText
    basis: MemoryBasis


class ResolveNoteArgs(TutorSchema):
    note_ref: MemoryReference
    reason: NonEmptyText


class TutorMemoryMutationReceipt(TutorSchema):
    kind: Literal["memory_mutation_receipt"] = "memory_mutation_receipt"
    action: Literal["upsert", "resolve"]
    note_ref: MemoryReference
    concept_key: NonEmptyText


class MarkCoverageArgs(TutorSchema):
    plan_item_id: UUID
    state: CoverageState
    evidence: NonEmptyText


class ReviseCanvasArgs(TutorSchema):
    block_ids: tuple[UUID, ...]
    prior_context: tuple[NonEmptyText, ...] = Field(
        default=(),
        description=(
            "Still-applicable earlier facts or resolved referents absent from the current learner "
            "message and selected blocks. Not a rewrite of the request or instructions for the edit."
        ),
    )
    fallback_task: NonEmptyText | None = Field(
        default=None,
        description="Revision task only for a turn without a learner message; ignored otherwise.",
    )
    source_policy: Literal["general_knowledge", "grounded", "strict_sources"] = Field(
        description=(
            "Whether the learner's sources reach this rewrite: general_knowledge sends no pages, "
            "grounded sends them and allows supplemental general knowledge, strict_sources sends "
            "them and forbids anything they do not support."
        )
    )

    @model_validator(mode="after")
    def cap_block_ids(self) -> "ReviseCanvasArgs":
        # One revision is one composition, and a composition's block-count envelope tops out at eight
        # (BlockCountEnvelope). A ninth id would ask the Composer for a rewrite it may not commit.
        if not 1 <= len(self.block_ids) <= 8:
            raise ValueError("revise_canvas accepts one to eight block ids")
        return self


class DraftPlanArgs(TutorSchema):
    goal: NonEmptyText
    constraints: tuple[NonEmptyText, ...]
    source_ids: tuple[UUID, ...]

    @model_validator(mode="after")
    def require_unique_sources(self) -> "DraftPlanArgs":
        if len(set(self.source_ids)) != len(self.source_ids):
            raise ValueError("draft_plan source_ids must be unique")
        return self


class RevisePlanArgs(TutorSchema):
    plan_id: UUID
    expected_version: int = Field(ge=1)
    feedback: NonEmptyText


class CreateTopicArgs(TutorSchema):
    topic: TopicCreateRequest


class AdoptPlanArgs(TutorSchema):
    plan_id: UUID
    expected_version: int = Field(ge=1)
    topic_id: UUID | None = None
    new_topic: TopicCreateRequest | None = None
    current_study_item_id: UUID | None = None

    @model_validator(mode="after")
    def select_one_topic(self) -> "AdoptPlanArgs":
        if self.topic_id is not None and self.new_topic is not None:
            raise ValueError("adopt_plan may select an existing Topic or create one, not both")
        return self


class StartLessonArgs(TutorSchema):
    plan_item_id: UUID | None = None


class ReadSourcePagesArgs(TutorSchema):
    source_id: UUID
    pages: tuple[int, ...]

    @model_validator(mode="after")
    def validate_pages(self) -> "ReadSourcePagesArgs":
        if not 1 <= len(self.pages) <= 8:
            raise ValueError("read_source_pages accepts one to eight pages")
        if any(page < 1 for page in self.pages):
            raise ValueError("source page numbers start at one")
        return self


class AttachSourceToTopicArgs(TutorSchema):
    source_id: UUID


class PlanToolError(TutorSchema):
    kind: Literal["tool_error"] = "tool_error"
    code: str
    message: str
    detail: object | None
    retryable: Literal[False] = False
