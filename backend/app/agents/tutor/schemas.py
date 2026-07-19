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
from app.plans.schemas import CoverageState

NonEmptyText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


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
    note_id: UUID
    reason: NonEmptyText


class MarkCoverageArgs(TutorSchema):
    plan_item_id: UUID
    state: CoverageState
    evidence: NonEmptyText


class ReviseCanvasArgs(InspectCanvasArgs):
    instruction: NonEmptyText
