import asyncio
from dataclasses import dataclass, field
from datetime import date
from typing import Annotated, Literal, Protocol
from uuid import NAMESPACE_URL, UUID, uuid5

from pydantic import BaseModel, ConfigDict, Field

from app.agents.models import ModelBinding
from app.agents.planner.schemas import PlanPageRange
from app.canvas.models import CanvasBlock
from app.canvas.schemas import (
    IllustrationBlock,
    PatchCommand,
    PatchOperation,
    PatchOrigin,
    PatchResult,
    QueueIllustrationResult,
    SourceRef,
)
from app.core.exceptions import StaleCanvasVersionError
from app.core.wake_channel import StudyWakeChannel
from app.memory.schemas import LearnerNoteView, MemoryBasis, MemoryKind, MemoryMutationReceipt, MemoryScope
from app.plans.schemas import CoverageReceipt, CoverageState
from app.plans.service import PlanService
from app.sources.grounding import GroundingPack
from app.sources.schemas import SourceAttachReceipt, SourceReadError, SourceReadResult


class SnapshotSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")


class CanvasDigestItem(SnapshotSchema):
    kind: Literal["block"] = "block"
    id: UUID
    position: int = Field(ge=0)
    type: str
    revision: int = Field(ge=1)
    status: str
    section: str | None
    semantic_label: str


class CanvasSectionDigest(SnapshotSchema):
    kind: Literal["section"] = "section"
    start_position: int = Field(ge=0)
    end_position: int = Field(ge=0)
    section: str | None
    block_count: int = Field(ge=1)
    block_types: tuple[str, ...]
    # Collapse drops ids; labels preserve what those blocks taught at low token cost.
    semantic_labels: tuple[str, ...] = Field(min_length=1)


CanvasDigestEntry = Annotated[
    CanvasDigestItem | CanvasSectionDigest,
    Field(discriminator="kind"),
]


class PinnedBlockPayload(SnapshotSchema):
    id: UUID
    type: str
    revision: int = Field(ge=1)
    status: str
    semantic_label: str
    payload: dict[str, object]
    source_refs: tuple[dict[str, object], ...]


class InteractionSignal(SnapshotSchema):
    event_id: UUID
    block_id: UUID
    block_revision: int = Field(ge=1)
    kind: Literal["quiz_answer", "predict_reveal_flip"]
    delivery: Literal["queued", "immediate"]
    state: dict[str, object]


class SettledWork(SnapshotSchema):
    kind: Literal["drawing", "source"]
    outcome: Literal["ready", "failed"]
    block_id: UUID | None
    title: str
    shows: str | None
    labels: tuple[str, ...]
    learner_sees: Literal["previous_drawing", "text_instead"] | None


class MemoryProjection(SnapshotSchema):
    id: UUID
    concept_key: str
    kind: str
    observation: str
    basis: str
    status: str


class SourceManifestItem(SnapshotSchema):
    id: UUID
    filename: str
    status: str
    page_count: int | None


class GroundingOmittedPage(SnapshotSchema):
    source_id: UUID
    page_number: int = Field(ge=1)


class TopicPlanItemProjection(SnapshotSchema):
    plan_item_id: UUID
    item_key: str
    title: str
    objective: str
    prerequisites: tuple[str, ...]
    page_ranges: tuple[PlanPageRange, ...]
    coverage: Literal["not_started", "in_progress", "covered"]


class TopicNeighborProjection(SnapshotSchema):
    plan_item_id: UUID
    title: str
    coverage: Literal["not_started", "in_progress", "covered"]


class TopicPlanProjection(SnapshotSchema):
    id: UUID
    version: int = Field(ge=1)
    title: str
    overview: str
    constraints: tuple[str, ...] = ()
    items: tuple[TopicPlanItemProjection, ...]


class TopicProjection(SnapshotSchema):
    id: UUID
    goal: str
    plan: TopicPlanProjection | None = None
    current_assignment: TopicPlanItemProjection | None = None
    neighbors: tuple[TopicNeighborProjection, ...] = ()


class StudySnapshot(SnapshotSchema):
    schema_version: Literal[1] = 1
    study_id: UUID = Field(exclude=True)
    user_id: UUID = Field(exclude=True)
    topic_id: UUID | None = Field(exclude=True)
    title: str
    language: str
    canvas_version: int = Field(ge=0)
    current_date: date
    thread_summary: dict[str, object] | None
    source_manifest: tuple[SourceManifestItem, ...]
    grounding_omitted_pages: int = Field(default=0, ge=0)
    grounding_omitted: tuple[GroundingOmittedPage, ...] = ()
    user_memory: tuple[MemoryProjection, ...] = Field(exclude=True)
    topic_memory: tuple[MemoryProjection, ...] = Field(exclude=True)
    # Per-run references are the only model-facing identity for learner notes. They cover notes in
    # the injected snapshot plus notes returned by memory tools later in this run; they are neither
    # persisted nor valid in another run.
    memory_note_refs: dict[str, UUID] = Field(default_factory=dict, exclude=True)
    topic: TopicProjection | None
    canvas_digest: tuple[CanvasDigestEntry, ...]
    interaction_signals: tuple[InteractionSignal, ...]
    settled_work: tuple[SettledWork, ...] = ()
    pinned_block: PinnedBlockPayload | None


class CanvasPatchService(Protocol):
    async def apply_patch(
        self,
        command: PatchCommand,
        *,
        event_emitter: StudyWakeChannel,
    ) -> PatchResult: ...


class CanvasInspectionService(Protocol):
    async def inspect(self, *, study_id: UUID, block_ids: tuple[UUID, ...]) -> tuple[CanvasBlock, ...]: ...

    async def revision_preview(
        self, *, study_id: UUID, block_ids: tuple[UUID, ...]
    ) -> tuple[CanvasBlock, ...]: ...

    async def neighborhood(
        self, *, study_id: UUID, anchor_ids: tuple[UUID, ...]
    ) -> tuple[CanvasBlock, ...]: ...


class IllustrationQueueService(Protocol):
    async def queue_illustration(
        self,
        *,
        command_id: UUID,
        study_id: UUID,
        run_id: UUID | None,
        expected_canvas_version: int,
        placeholder: IllustrationBlock,
        fallback_source_refs: tuple[SourceRef, ...],
        request: dict[str, object],
        target_block_id: UUID | None,
        expected_block_revision: int | None,
        citable_pages: tuple[SourceRef, ...] | None,
        event_emitter: StudyWakeChannel,
    ) -> QueueIllustrationResult: ...


class LearnerMemoryService(Protocol):
    async def projected_notes(
        self, *, study_id: UUID, user_id: UUID
    ) -> tuple[tuple[LearnerNoteView, ...], tuple[LearnerNoteView, ...], str]: ...

    async def remember_note(
        self,
        *,
        study_id: UUID,
        user_id: UUID,
        run_id: UUID,
        scope: MemoryScope,
        kind: MemoryKind,
        concept_key: str,
        observation: str,
        basis: MemoryBasis,
    ) -> MemoryMutationReceipt: ...

    async def resolve_note(
        self,
        *,
        study_id: UUID,
        user_id: UUID,
        run_id: UUID,
        note_id: UUID,
        reason: str,
    ) -> MemoryMutationReceipt: ...


class PlanCoverageService(Protocol):
    async def mark_coverage(
        self,
        *,
        study_id: UUID,
        user_id: UUID,
        run_id: UUID,
        plan_item_id: UUID,
        state: CoverageState,
        evidence: str,
    ) -> CoverageReceipt: ...


class SourceGroundingService(Protocol):
    async def grounding_pack(
        self,
        *,
        study_id: UUID,
        source_ids: tuple[UUID, ...] | None = None,
        required_pages: frozenset[tuple[UUID, int]] = frozenset(),
        required_only: bool = False,
    ) -> GroundingPack: ...

    async def read_pages(
        self,
        *,
        study_id: UUID,
        user_id: UUID,
        source_id: UUID,
        pages: tuple[int, ...],
    ) -> SourceReadResult | SourceReadError: ...

    async def attach_to_topic(
        self,
        *,
        study_id: UUID,
        user_id: UUID,
        source_id: UUID,
    ) -> SourceAttachReceipt | SourceReadError: ...


@dataclass(frozen=True)
class AgentServices:
    canvas: CanvasPatchService
    canvas_inspector: CanvasInspectionService
    illustrations: IllustrationQueueService
    memory: LearnerMemoryService
    coverage: PlanCoverageService
    plans: PlanService
    sources: SourceGroundingService


@dataclass(frozen=True)
class CancellationToken:
    cancel_requested: asyncio.Event
    shutdown_requested: asyncio.Event

    @property
    def requested(self) -> bool:
        return self.cancel_requested.is_set() or self.shutdown_requested.is_set()


@dataclass(frozen=True)
class CommittedPatch:
    origin: PatchOrigin
    result: PatchResult


@dataclass(frozen=True)
class PatchFailure:
    origin: PatchOrigin
    code: str
    message: str
    detail: object | None = None


@dataclass
class CanvasRunState:
    expected_canvas_version: int
    revision_preview_ids: set[UUID] = field(default_factory=set)
    revision_preview_version: int | None = None
    committed: list[CommittedPatch] = field(default_factory=list)
    failures: list[PatchFailure] = field(default_factory=list)
    queued_illustration_ids: list[UUID] = field(default_factory=list)
    _command_ids: set[UUID] = field(default_factory=set)
    _call_sequence: int = 0
    _lock: asyncio.Lock = field(default_factory=asyncio.Lock)


@dataclass
class ToolAvailability:
    # The run's live view of the Topic, not the projection snapshot's: adopt_plan and create_topic
    # move the study into one mid-turn, and the tools they un-filter must resolve the same Topic the
    # receipt just named. A bool cannot carry that, and the snapshot is bound once per run.
    topic_id: UUID | None
    has_source: bool

    @property
    def has_topic(self) -> bool:
        return self.topic_id is not None


@dataclass(frozen=True)
class AppDeps:
    study: StudySnapshot
    services: AgentServices
    run_id: UUID
    cancellation: CancellationToken
    event_emitter: StudyWakeChannel
    composer_model: ModelBinding
    planner_model: ModelBinding
    canvas: CanvasRunState
    tool_availability: ToolAvailability
    current_learner_request: str | None = None
    composition_placement: Literal["append", "revise"] | None = None
    composition_scope: tuple[UUID, ...] = ()
    composition_citable_pages: frozenset[tuple[UUID, int]] | None = None
    launched_run_ids: list[UUID] = field(default_factory=list)
    launched_job_ids: list[UUID] = field(default_factory=list)
    pages_read_this_turn: set[tuple[UUID, int]] = field(default_factory=set)

    async def queue_illustration(
        self,
        placeholder: IllustrationBlock,
        fallback_source_refs: tuple[SourceRef, ...],
        request: dict[str, object],
        *,
        tool_call_id: str | None,
        target_block_id: UUID | None = None,
        expected_block_revision: int | None = None,
    ) -> QueueIllustrationResult:
        async with self.canvas._lock:
            self.canvas._call_sequence += 1
            call_identity = tool_call_id or f"call-{self.canvas._call_sequence}"
            command_id = uuid5(NAMESPACE_URL, f"nebula:{self.run_id}:queue_illustration:{call_identity}")
            try:
                result = await self.services.illustrations.queue_illustration(
                    command_id=command_id,
                    study_id=self.study.study_id,
                    run_id=self.run_id,
                    expected_canvas_version=self.canvas.expected_canvas_version,
                    placeholder=placeholder,
                    fallback_source_refs=fallback_source_refs,
                    request=request,
                    target_block_id=target_block_id,
                    expected_block_revision=expected_block_revision,
                    citable_pages=(
                        tuple(
                            SourceRef(source_id=source_id, page_number=page_number)
                            for source_id, page_number in self.composition_citable_pages
                        )
                        if self.composition_citable_pages is not None
                        else None
                    ),
                    event_emitter=self.event_emitter,
                )
            except StaleCanvasVersionError as exc:
                self._sync_expected_canvas_version(exc.actual)
                raise
            self._sync_expected_canvas_version(result.canvas_version)
            if result.block_id not in self.canvas.queued_illustration_ids:
                self.canvas.queued_illustration_ids.append(result.block_id)
            if result.job_id not in self.launched_job_ids:
                self.launched_job_ids.append(result.job_id)
            return result

    async def commit_patch(
        self,
        operations: tuple[PatchOperation, ...],
        *,
        origin: PatchOrigin,
        tool_call_id: str | None,
    ) -> PatchResult:
        async with self.canvas._lock:
            self.canvas._call_sequence += 1
            call_identity = tool_call_id or f"call-{self.canvas._call_sequence}"
            command_id = uuid5(
                NAMESPACE_URL,
                f"nebula:{self.run_id}:{origin}:{call_identity}",
            )
            command = PatchCommand(
                command_id=command_id,
                study_id=self.study.study_id,
                run_id=self.run_id,
                origin=origin,
                expected_canvas_version=self.canvas.expected_canvas_version,
                operations=operations,
                citable_pages=(
                    tuple(
                        SourceRef(source_id=source_id, page_number=page_number)
                        for source_id, page_number in self.composition_citable_pages
                    )
                    if self.composition_citable_pages is not None
                    else None
                ),
            )
            try:
                result = await self.services.canvas.apply_patch(
                    command,
                    event_emitter=self.event_emitter,
                )
            except StaleCanvasVersionError as exc:
                # Job-origin swaps bump canvas_version without this run's CanvasRunState.
                self._sync_expected_canvas_version(exc.actual)
                raise
            self._sync_expected_canvas_version(result.canvas_version)
            if command_id not in self.canvas._command_ids:
                self.canvas.committed.append(CommittedPatch(origin=origin, result=result))
                self.canvas._command_ids.add(command_id)
            return result

    def _sync_expected_canvas_version(self, version: int) -> None:
        self.canvas.expected_canvas_version = max(self.canvas.expected_canvas_version, version)

    def record_failure(
        self,
        *,
        origin: PatchOrigin,
        code: str,
        message: str,
        detail: object | None = None,
    ) -> None:
        self.canvas.failures.append(
            PatchFailure(
                origin=origin,
                code=code,
                message=message,
                detail=detail,
            )
        )
