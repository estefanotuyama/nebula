from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class MemorySchema(BaseModel):
    model_config = ConfigDict(extra="forbid")


MemoryScope = Literal["user", "topic"]
MemoryKind = Literal[
    "struggle",
    "misconception",
    "clicked",
    "prior_knowledge",
    "goal_constraint",
    "preference",
]
MemoryBasis = Literal["stated", "inferred"]
MemoryStatus = Literal["active", "resolved", "superseded"]


class LearnerNoteState(MemorySchema):
    id: UUID
    user_id: UUID
    scope: MemoryScope
    topic_id: UUID | None
    concept_key: str
    kind: MemoryKind
    observation: str
    basis: MemoryBasis
    status: MemoryStatus
    evidence_refs: tuple[dict[str, object], ...]
    last_observed_at: datetime
    created_at: datetime
    updated_at: datetime


class LearnerNoteView(MemorySchema):
    id: UUID
    scope: MemoryScope
    concept_key: str
    kind: MemoryKind
    observation: str
    basis: MemoryBasis
    status: MemoryStatus
    last_observed_at: datetime


class LearnerMemoryPromptNote(MemorySchema):
    kind: MemoryKind
    basis: MemoryBasis
    observation: str


class LearnerMemoryContext(MemorySchema):
    global_notes: tuple[LearnerMemoryPromptNote, ...] = ()
    current_topic_notes: tuple[LearnerMemoryPromptNote, ...] = ()


class MemoryMutationReceipt(MemorySchema):
    kind: Literal["memory_mutation_receipt"] = "memory_mutation_receipt"
    action: Literal["upsert", "resolve"]
    note: LearnerNoteView
    event_seq: int = Field(ge=1)
    undo_event_id: int = Field(ge=1)


class MemoryUndoReceipt(MemorySchema):
    event_id: int = Field(ge=1)
    event_seq: int = Field(ge=1)
    restored_note: LearnerNoteView | None
    already_undone: bool
