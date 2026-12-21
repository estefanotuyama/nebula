from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from app.agents.illustrator.schemas import IllustrationRequest
from app.canvas.schemas import (
    AnalogyBlock,
    AppendOperation,
    CalloutBlock,
    ChartBlock,
    CodeBlock,
    ComparisonBlock,
    FlowBlock,
    FormulaBlock,
    HeadingBlock,
    KeyPointsBlock,
    MisconceptionBlock,
    PredictRevealBlock,
    QuizBlock,
    ReplaceOperation,
    SourceRef,
    TableBlock,
    TextBlock,
    TimelineBlock,
    WorkedExampleBlock,
)

NonEmptyText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]

# The canvas union minus the three members no composition may carry. plan is reserved to
# origin="plan_projection" and image to a supplying path that does not exist, both rejected in
# canvas/service.py; an illustration reaches the canvas only through queue_illustration, which builds
# the placeholder itself -- a directly authored one commits active with svg unset and renders a
# permanent "Illustration unavailable" without the mandatory fallback.
AuthoredBlock = Annotated[
    HeadingBlock
    | TextBlock
    | CalloutBlock
    | KeyPointsBlock
    | TableBlock
    | ComparisonBlock
    | TimelineBlock
    | ChartBlock
    | FormulaBlock
    | CodeBlock
    | FlowBlock
    | QuizBlock
    | PredictRevealBlock
    | WorkedExampleBlock
    | MisconceptionBlock
    | AnalogyBlock,
    Field(discriminator="type"),
]


class ComposerAppendOperation(AppendOperation):
    blocks: tuple[AuthoredBlock, ...] = Field(  # type: ignore -- the narrowing is the point
        json_schema_extra={"minItems": 1, "maxItems": 3}
    )


class ComposerReplaceOperation(ReplaceOperation):
    block: AuthoredBlock  # type: ignore -- the narrowing is the point


# insert_after is left out for the same reason it left the prompts: it is implemented and no agent
# path can reach it, so offering it can only spend a turn on a patch the placement gate rejects.
ComposerPatchOperation = Annotated[
    ComposerAppendOperation | ComposerReplaceOperation,
    Field(discriminator="op"),
]


class Schema(BaseModel):
    model_config = ConfigDict(extra="forbid")


class AudienceFrame(Schema):
    level: Literal["beginner", "intermediate", "advanced", "mixed"] = Field(
        description=(
            "Supplied by the application; always mixed because nothing records a learner level. "
            "Anything set here is replaced."
        )
    )
    language: NonEmptyText = Field(
        description=(
            "Supplied by the application from the learner's recorded language, including a note "
            "written this turn; anything set here is replaced. The value is the language the "
            "segment is written in, named plainly and with its variety when that matters, such as "
            'Brazilian Portuguese rather than Portuguese. "undetermined" means the learner has '
            "given no language signal at all."
        )
    )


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
    audience: AudienceFrame = Field(
        description=(
            "Supplied by the application from recorded learner memory, including a language note "
            "written this turn. Level is always mixed because nothing records one. Leave a "
            "placeholder: anything written here is replaced."
        ),
    )
    constraints: tuple[NonEmptyText, ...] = Field(
        description=(
            "Requirements the segment must satisfy: what to cover or leave out, and scope the "
            "learner already settled. The Composer honors each exactly, so write only what must hold."
        )
    )
    prior_context: tuple[NonEmptyText, ...] = Field(
        default=(),
        description=(
            "Earlier facts or resolved referents missing from the objective and available canvas. "
            "Fallible context, not requirements or a second task; the objective supersedes conflicts."
        ),
    )
    plan_constraints: tuple[NonEmptyText, ...] = Field(
        default=(),
        description="Application-supplied plan constraints; apply only when relevant.",
    )
    style_contract: tuple[NonEmptyText, ...] = Field(
        description=(
            "Presentation commitments the segment must honor, such as a register, a notation, or a "
            "pace the learner has asked for. Leave it empty when none apply."
        )
    )
    block_count: BlockCountEnvelope
    plan_item: PlanItemContext | None = Field(
        description="Application-supplied full lesson item; objective scopes this segment. Leave null."
    )
    focus_blocks: tuple[FocusBlock, ...] = Field(
        default=(),
        description=(
            "The exact blocks an in-place rewrite replaces, each with the full payload needed to "
            "rewrite it. Supplied by the application from the canvas. Leave it empty: an appended "
            "segment has nothing in focus, and the canvas it lands in is read on the other side."
        ),
    )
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
    fallback: AuthoredBlock
    block_id: UUID | None = None
    expected_revision: int | None = Field(default=None, ge=1)

    @model_validator(mode="after")
    def validate_target(self) -> "QueueIllustrationArgs":
        if (self.block_id is None) != (self.expected_revision is None):
            raise ValueError("block_id and expected_revision must be supplied together")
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
    pending_illustration_ids: tuple[UUID, ...] = ()
    # What the learner sees where those drawings go until each job finishes.
    pending_illustration_view: Literal["blank_placeholder", "previous_drawing"] | None = None
    canvas_version: int = Field(ge=0)
    failures: tuple[CompositionFailure, ...]
    # The one ComposerCompletion field the application does not discard, sharing a receipt the Tutor
    # is told to read as current application truth. The claimed_ prefix its siblings on
    # ComposerCompletion already carry is the marker: it is the only form of the field the Tutor sees,
    # since a tool return reaches the model as serialized JSON and Field(description=...) does not.
    claimed_objectives: tuple[str, ...]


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
