from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from app.agents.illustrator.schemas import IllustrationRequest
from app.canvas.schemas import Block, SourceRef

NonEmptyText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


class Schema(BaseModel):
    model_config = ConfigDict(extra="forbid")


class AudienceFrame(Schema):
    level: Literal["beginner", "intermediate", "advanced", "mixed"]
    language: NonEmptyText
    relevant_memory: tuple[NonEmptyText, ...]


class PlanItemContext(Schema):
    item_key: NonEmptyText
    title: NonEmptyText
    objective: NonEmptyText


class FocusBlock(Schema):
    block_id: UUID
    type: NonEmptyText
    revision: int = Field(ge=1)
    semantic_label: NonEmptyText
    payload: dict[str, object]
    source_refs: tuple[SourceRef, ...]


class CanvasNeighborhood(Schema):
    kind: Literal["canvas_neighborhood"] = "canvas_neighborhood"
    blocks: tuple[FocusBlock, ...]


class GroundingPage(Schema):
    source_ref: SourceRef
    title: NonEmptyText | None
    content: NonEmptyText


class BlockCountEnvelope(Schema):
    minimum: int
    maximum: int

    @model_validator(mode="after")
    def validate_range(self) -> "BlockCountEnvelope":
        if not 1 <= self.minimum <= self.maximum <= 8:
            raise ValueError("composition block count must stay within the one-to-eight block envelope")
        return self


class ComposeBrief(Schema):
    schema_version: Literal[1]
    mode: Literal["compose", "revise"] = Field(
        default="compose",
        description=(
            "compose authors a new segment under a three-to-eight block envelope; "
            "revise rewrites the brief's focus blocks in place and appends nothing."
        ),
    )
    objective: NonEmptyText
    depth: Literal["quick", "standard", "deep"] = Field(
        description=(
            "How far the segment develops the objective: quick answers it, standard teaches it, "
            "deep adds mechanism, edge cases, and transfer."
        )
    )
    audience: AudienceFrame
    constraints: tuple[NonEmptyText, ...]
    style_contract: tuple[NonEmptyText, ...] = Field(
        description=(
            "Presentation commitments the segment must honor, such as a register, a notation, or a "
            "pace the learner has asked for. Leave it empty when none apply."
        )
    )
    block_count: BlockCountEnvelope
    plan_item: PlanItemContext | None = Field(
        description=(
            "The adopted plan item this segment teaches, or null when the segment answers the "
            "conversation rather than a plan item."
        )
    )
    focus_blocks: tuple[FocusBlock, ...]
    source_policy: Literal["general_knowledge", "grounded", "strict_sources"] = Field(
        description=(
            "Whether the learner's sources reach the Composer at all: general_knowledge sends no "
            "pages, grounded sends them and allows supplemental general knowledge, strict_sources "
            "sends them and forbids anything they do not support."
        )
    )
    required_pages: tuple[SourceRef, ...] = Field(
        default=(),
        description=(
            "Pages you read with read_source_pages that this segment must be able to cite. The "
            "application looks each one up and puts it at the front of the grounding, ahead of the "
            "rest of the deck, so a page the whole-deck pack would otherwise drop still arrives. "
            "Leave it empty when the pack is enough; a page this Study cannot read is left out."
        ),
    )
    grounding: tuple[GroundingPage, ...] = Field(
        default=(),
        description=(
            "Supplied by the application from the stored pages. Leave it empty: anything written "
            "here is replaced."
        ),
    )
    grounding_omitted_pages: int = Field(
        default=0,
        ge=0,
        description=(
            "How many of the learner's source pages did not fit the grounding budget. Supplied by "
            "the application; leave it at zero."
        ),
    )

    @model_validator(mode="after")
    def validate_mode_envelope(self) -> "ComposeBrief":
        if self.mode == "compose" and self.block_count.minimum < 3:
            raise ValueError("new compositions require a three-to-eight block envelope")
        if self.mode == "revise" and not self.focus_blocks:
            raise ValueError("revisions require at least one focus block")
        return self


class NewSegmentBrief(ComposeBrief):
    # compose_canvas only appends, and apply_canvas_patch rejects every replace under an append
    # placement: a revise brief here is a run that can only end failed. Revisions reach the Composer
    # through revise_canvas, which builds their brief itself.
    mode: Literal["compose"] = "compose"  # type: ignore -- the narrowing is the point


class BlockReceipt(Schema):
    kind: Literal["block_receipt"] = "block_receipt"
    command_id: UUID
    block_id: UUID
    revision: int = Field(ge=1)
    canvas_version: int = Field(ge=1)
    event_seq: int = Field(ge=1)
    warnings: tuple[str, ...]


class PatchReceipt(Schema):
    kind: Literal["patch_receipt"] = "patch_receipt"
    command_id: UUID
    canvas_version: int = Field(ge=1)
    event_seq: int = Field(ge=1)
    blocks: tuple[BlockReceipt, ...]
    warnings: tuple[str, ...]


class PatchConflict(Schema):
    kind: Literal["tool_error"] = "tool_error"
    code: str
    message: str
    detail: object | None
    retryable: Literal[False] = False


class QueueIllustrationArgs(Schema):
    request: IllustrationRequest
    fallback: Block

    @model_validator(mode="after")
    def validate_fallback(self) -> "QueueIllustrationArgs":
        if self.fallback.type == "illustration":
            raise ValueError("the pre-authored fallback must not itself be an illustration")
        return self


class IllustrationQueueReceipt(Schema):
    kind: Literal["illustration_queued"] = "illustration_queued"
    job_id: UUID
    block_id: UUID
    canvas_version: int = Field(ge=1)
    event_seq: int = Field(ge=1)


class CompositionFailure(Schema):
    code: str
    message: str
    detail: object | None


class CompositionReport(Schema):
    kind: Literal["composition_report"] = "composition_report"
    schema_version: Literal[1] = 1
    status: Literal["completed", "partial", "failed"]
    block_ids: tuple[UUID, ...]
    canvas_version: int = Field(ge=0)
    failures: tuple[CompositionFailure, ...]
    addressed_objectives: tuple[str, ...]


class ClaimedCompositionFailure(Schema):
    # Advisory claim the app discards; omits detail because the strict output schema cannot carry a
    # free-form object. The receipts-derived CompositionReport.failures carries the real detail.
    code: str
    message: str


class ComposerCompletion(Schema):
    schema_version: Literal[1]
    claimed_status: Literal["completed", "partial", "failed"]
    claimed_block_ids: tuple[UUID, ...]
    claimed_failures: tuple[ClaimedCompositionFailure, ...]
    addressed_objectives: tuple[NonEmptyText, ...]
