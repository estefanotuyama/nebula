import asyncio
from datetime import UTC, datetime, timedelta
from typing import Any, cast
from uuid import UUID, uuid4

import pytest
from pydantic import ValidationError
from pydantic_ai.messages import (
    ModelMessage,
    ModelRequest,
    ModelResponse,
    TextPart,
    ToolCallPart,
    ToolReturnPart,
)
from pydantic_ai.models.function import AgentInfo, FunctionModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.agents.deps import (
    AgentServices,
    AppDeps,
    CancellationToken,
    CanvasRunState,
    StudySnapshot,
    ToolAvailability,
)
from app.agents.models import ModelBinding
from app.agents.tutor.agent import SOURCE_TOOL_NAMES, TOPIC_TOOL_NAMES, tutor_agent
from app.agents.tutor.prompts import TUTOR_SYSTEM_PROMPT
from app.agents.tutor.schemas import InspectCanvasArgs
from app.canvas.models import CanvasBlock
from app.canvas.schemas import CommittedBlock, PatchCommand, PatchResult
from app.canvas.service import CanvasInspectorService
from app.core.models import User
from app.core.wake_channel import InMemoryStudyEventBus, StudyWakeChannel
from app.memory.models import LearnerNote
from app.memory.service import MemoryService, rank_notes
from app.runs.executor import FakeRunExecutor
from app.runs.lifecycle import RunLifecycle
from app.runs.live_chat import LiveChatHub
from app.runs.models import Run, RunEvent
from app.runs.tasks import RunControl
from app.studies.models import Study
from app.studies.projection import (
    PROJECTION_TOKEN_BUDGET,
    _canvas_digest,
    build_study_projection,
    canvas_digest_statement,
    estimate_projection_tokens,
)
from app.topics.models import Topic


class RecordingWake(StudyWakeChannel):
    def __init__(self) -> None:
        self.study_ids: list[UUID] = []

    async def poke(self, study_id: UUID) -> None:
        self.study_ids.append(study_id)


def session_factory(db_session: AsyncSession) -> async_sessionmaker[AsyncSession]:
    bind = db_session.bind
    assert bind is not None
    return async_sessionmaker(bind, expire_on_commit=False)


async def seed_study_and_run(
    db_session: AsyncSession,
    *,
    in_topic: bool = False,
) -> tuple[UUID, UUID, UUID, UUID | None]:
    user = User()
    db_session.add(user)
    await db_session.flush()
    user_id = user.id
    topic_id: UUID | None = None
    if in_topic:
        topic = Topic(user_id=user_id, name="Databases", goal="Understand durable state")
        db_session.add(topic)
        await db_session.flush()
        topic_id = topic.id
    study = Study(
        user_id=user_id,
        topic_id=topic_id,
        title="Tutor completion",
        language="en",
        canvas_version=0,
        last_activity_at=datetime.now(UTC),
    )
    db_session.add(study)
    await db_session.flush()
    study_id = study.id
    run = Run(
        study_id=study_id,
        run_seq=1,
        trigger="message",
        status="running",
        model_messages=[],
        schema_version=1,
    )
    db_session.add(run)
    await db_session.flush()
    run_id = run.id
    await db_session.commit()
    return user_id, study_id, run_id, topic_id


async def test_memory_upsert_is_scope_safe_ranked_and_undoable(db_session: AsyncSession) -> None:
    user_id, study_id, run_id, topic_id = await seed_study_and_run(db_session, in_topic=True)
    assert topic_id is not None
    wake = RecordingWake()
    memory = MemoryService(session_factory=session_factory(db_session), wake_channel=wake)

    first = await memory.remember_note(
        study_id=study_id,
        user_id=user_id,
        run_id=run_id,
        scope="user",
        kind="preference",
        concept_key="explanation_style",
        observation="Prefer concrete examples.",
        basis="stated",
    )
    second = await memory.remember_note(
        study_id=study_id,
        user_id=user_id,
        run_id=run_id,
        scope="user",
        kind="preference",
        concept_key="explanation_style",
        observation="Prefer a concrete example before notation.",
        basis="stated",
    )
    topic_note = await memory.remember_note(
        study_id=study_id,
        user_id=user_id,
        run_id=run_id,
        scope="topic",
        kind="struggle",
        concept_key="transactions",
        observation="Confuses durability with isolation.",
        basis="inferred",
    )

    async with session_factory(db_session)() as session:
        notes = tuple((await session.scalars(select(LearnerNote).order_by(LearnerNote.concept_key))).all())
        memory_events = tuple(
            (
                await session.scalars(
                    select(RunEvent)
                    .where(RunEvent.study_id == study_id, RunEvent.kind == "memory.updated")
                    .order_by(RunEvent.event_seq)
                )
            ).all()
        )

    assert len(notes) == 2
    assert {note.scope for note in notes} == {"user", "topic"}
    assert second.note.id == first.note.id
    assert all(event.payload["undo_event_id"] == event.id for event in memory_events)
    ranked = rank_notes(notes, current_concept_keys=frozenset({"transactions"}))
    assert ranked[0].id == topic_note.note.id

    undone = await memory.undo_event(user_id=user_id, event_id=second.undo_event_id)

    async with session_factory(db_session)() as session:
        restored = await session.get(LearnerNote, first.note.id)

    assert undone.restored_note is not None
    assert restored is not None
    assert restored.observation == "Prefer concrete examples."
    assert len(wake.study_ids) == 4


async def test_canvas_digest_uses_narrow_columns_and_collapses_old_regions(
    db_session: AsyncSession,
) -> None:
    statement = str(canvas_digest_statement(uuid4()))
    assert "canvas_blocks.payload" not in statement
    rows = tuple(
        (
            uuid4(),
            position,
            "heading" if position in {0, 25} else "text",
            1,
            "active",
            "First section" if position == 0 else "Second section" if position == 25 else f"Block {position}",
        )
        for position in range(61)
    )

    digest = _canvas_digest(rows)

    assert any(entry.kind == "section" for entry in digest)
    blocks = [entry for entry in digest if entry.kind == "block"]
    assert [entry.position for entry in blocks[-12:]] == list(range(49, 61))

    _, study_id, _, _ = await seed_study_and_run(db_session)
    block_id = uuid4()
    block = CanvasBlock(
        id=block_id,
        study_id=study_id,
        position=0,
        type="text",
        revision=1,
        status="active",
        semantic_label="Visible payload",
        payload={"content": "The full payload is available on demand."},
        source_refs=None,
    )
    db_session.add(block)
    await db_session.commit()
    inspector = CanvasInspectorService(session_factory(db_session))

    inspected = await inspector.inspect(study_id=study_id, block_ids=(block_id,))

    assert inspected[0].payload == {"content": "The full payload is available on demand."}
    with pytest.raises(ValidationError, match="at most ten"):
        InspectCanvasArgs(block_ids=tuple(uuid4() for _ in range(11)))


async def test_projection_injects_only_contract_data_and_stays_within_budget(
    db_session: AsyncSession,
) -> None:
    user_id, standalone_id, standalone_run_id, _ = await seed_study_and_run(db_session)
    other_study = Study(
        user_id=user_id,
        title="Other study",
        language="en",
        canvas_version=0,
        last_activity_at=datetime.now(UTC),
    )
    db_session.add(other_study)
    await db_session.flush()
    other_study_id = other_study.id
    db_session.add(
        Run(
            study_id=other_study_id,
            run_seq=1,
            trigger="message",
            status="completed",
            model_messages=[],
            schema_version=1,
        )
    )
    for position in range(75):
        db_session.add(
            CanvasBlock(
                study_id=standalone_id,
                position=position,
                type="text",
                revision=1,
                status="active",
                semantic_label=f"Digest block {position}",
                payload={"content": "payload must not enter the digest"},
                source_refs=None,
            )
        )
    await db_session.commit()

    projection = await build_study_projection(
        db_session,
        run_id=standalone_run_id,
        system_prompt=TUTOR_SYSTEM_PROMPT,
    )

    assert projection is not None
    assert projection.snapshot.topic is None
    assert projection.snapshot.topic_memory == ()
    assert any(entry.kind == "section" for entry in projection.snapshot.canvas_digest)
    injected_snapshot = projection.snapshot.model_dump_json()
    assert "Other study" not in injected_snapshot
    assert "payload must not enter the digest" not in injected_snapshot
    assert estimate_projection_tokens(projection) <= PROJECTION_TOKEN_BUDGET


async def test_projection_includes_topic_memory_without_other_study_history(
    db_session: AsyncSession,
) -> None:
    user_id, _study_id, run_id, topic_id = await seed_study_and_run(db_session, in_topic=True)
    assert topic_id is not None
    now = datetime.now(UTC)
    db_session.add_all(
        [
            LearnerNote(
                user_id=user_id,
                scope="user",
                topic_id=None,
                concept_key="pacing",
                kind="preference",
                observation="Prefer short steps.",
                basis="stated",
                status="active",
                evidence_refs=[],
                last_observed_at=now,
            ),
            LearnerNote(
                user_id=user_id,
                scope="topic",
                topic_id=topic_id,
                concept_key="transactions",
                kind="struggle",
                observation="Needs the commit boundary explained.",
                basis="inferred",
                status="active",
                evidence_refs=[],
                last_observed_at=now - timedelta(minutes=1),
            ),
        ]
    )
    await db_session.commit()

    projection = await build_study_projection(
        db_session,
        run_id=run_id,
        system_prompt=TUTOR_SYSTEM_PROMPT,
    )

    assert projection is not None
    assert projection.snapshot.topic is not None
    assert projection.snapshot.topic.goal == "Understand durable state"
    assert [note.concept_key for note in projection.snapshot.user_memory] == ["pacing"]
    assert [note.concept_key for note in projection.snapshot.topic_memory] == ["transactions"]


async def test_projection_caps_global_and_topic_memory(db_session: AsyncSession) -> None:
    user_id, _study_id, run_id, topic_id = await seed_study_and_run(db_session, in_topic=True)
    assert topic_id is not None
    now = datetime.now(UTC)
    for index in range(13):
        db_session.add(
            LearnerNote(
                user_id=user_id,
                scope="user",
                topic_id=None,
                concept_key=f"user-{index}",
                kind="preference",
                observation=f"User memory {index}",
                basis="stated",
                status="active",
                evidence_refs=[],
                last_observed_at=now - timedelta(minutes=index),
            )
        )
        db_session.add(
            LearnerNote(
                user_id=user_id,
                scope="topic",
                topic_id=topic_id,
                concept_key=f"topic-{index}",
                kind="struggle",
                observation=f"Topic memory {index}",
                basis="inferred",
                status="active",
                evidence_refs=[],
                last_observed_at=now - timedelta(minutes=index),
            )
        )
    await db_session.commit()

    projection = await build_study_projection(
        db_session,
        run_id=run_id,
        system_prompt=TUTOR_SYSTEM_PROMPT,
    )

    assert projection is not None
    assert len(projection.snapshot.user_memory) == 10
    assert len(projection.snapshot.topic_memory) == 12


async def test_filtered_toolset_hides_topic_tools_and_rechecks_after_state_change() -> None:
    study_id = uuid4()
    user_id = uuid4()
    run_id = uuid4()
    availability = ToolAvailability(has_topic=False, has_source=False)
    seen_tools: list[set[str]] = []

    def tutor_function(_: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        seen_tools.append({tool.name for tool in info.function_tools})
        if len(seen_tools) == 1:
            availability.has_topic = True
            return ModelResponse(
                parts=[
                    ToolCallPart(
                        tool_name="quick_block",
                        args={"block": {"type": "text", "content": "A small note."}},
                        tool_call_id="quick-1",
                    )
                ]
            )
        return ModelResponse(parts=[TextPart(content="Done.")])

    deps = AppDeps(
        study=StudySnapshot(
            study_id=study_id,
            user_id=user_id,
            topic_id=None,
            title="Filtered tools",
            language="en",
            canvas_version=0,
            current_date=datetime.now(UTC).date(),
            thread_summary=None,
            source_manifest=(),
            user_memory=(),
            topic_memory=(),
            topic=None,
            canvas_digest=(),
            interaction_signals=(),
            pinned_block=None,
        ),
        services=AgentServices(
            canvas=cast(Any, _StubCanvas()),
            canvas_inspector=cast(Any, _StubInspector()),
            illustrations=cast(Any, object()),
            memory=cast(Any, _StubMemory()),
            coverage=cast(Any, _StubCoverage()),
            plans=cast(Any, _StubPlans()),
            sources=cast(Any, object()),
        ),
        run_id=run_id,
        cancellation=CancellationToken(asyncio.Event(), asyncio.Event()),
        event_emitter=InMemoryStudyEventBus(),
        composer_model=ModelBinding(model=FunctionModel(_composer_stub), settings={"thinking": "low"}),
        planner_model=ModelBinding(model=FunctionModel(_planner_stub), settings={"thinking": "xhigh"}),
        canvas=CanvasRunState(expected_canvas_version=0),
        tool_availability=availability,
    )

    result = await tutor_agent.run(
        "Add a note.",
        deps=deps,
        model=FunctionModel(tutor_function),
    )

    assert result.output == "Done."
    assert TOPIC_TOOL_NAMES.isdisjoint(seen_tools[0])
    assert SOURCE_TOOL_NAMES.isdisjoint(seen_tools[0])
    assert seen_tools[1] >= TOPIC_TOOL_NAMES


async def test_adopt_plan_rejects_a_model_claim_without_current_turn_acceptance_evidence() -> None:
    plans = _RejectingPlans()
    deps = AppDeps(
        study=StudySnapshot(
            study_id=uuid4(),
            user_id=uuid4(),
            topic_id=None,
            title="Acceptance evidence",
            language="en",
            canvas_version=0,
            current_date=datetime.now(UTC).date(),
            thread_summary=None,
            source_manifest=(),
            user_memory=(),
            topic_memory=(),
            topic=None,
            canvas_digest=(),
            interaction_signals=(),
            pinned_block=None,
        ),
        services=AgentServices(
            canvas=cast(Any, _StubCanvas()),
            canvas_inspector=cast(Any, _StubInspector()),
            illustrations=cast(Any, object()),
            memory=cast(Any, _StubMemory()),
            coverage=cast(Any, _StubCoverage()),
            plans=cast(Any, plans),
            sources=cast(Any, object()),
        ),
        run_id=uuid4(),
        cancellation=CancellationToken(asyncio.Event(), asyncio.Event()),
        event_emitter=InMemoryStudyEventBus(),
        composer_model=ModelBinding(model=FunctionModel(_composer_stub), settings={"thinking": "low"}),
        planner_model=ModelBinding(model=FunctionModel(_planner_stub), settings={"thinking": "xhigh"}),
        canvas=CanvasRunState(expected_canvas_version=0),
        tool_availability=ToolAvailability(has_topic=False, has_source=False),
    )

    refusals: list[str] = []

    def tutor_function(messages: list[ModelMessage], _: AgentInfo) -> ModelResponse:
        refusals.extend(
            str(part.content)
            for message in messages
            if isinstance(message, ModelRequest)
            for part in message.parts
            if isinstance(part, ToolReturnPart) and part.tool_name == "adopt_plan"
        )
        if not refusals:
            return ModelResponse(
                parts=[
                    ToolCallPart(
                        tool_name="adopt_plan",
                        tool_call_id="unsupported-acceptance",
                        args={"request": {"plan_id": str(uuid4()), "expected_version": 1}},
                    )
                ]
            )
        return ModelResponse(parts=[TextPart(content="I need your explicit acceptance first.")])

    result = await tutor_agent.run(
        "The model says the plan is accepted.",
        deps=deps,
        model=FunctionModel(tutor_function),
    )

    assert result.output == "I need your explicit acceptance first."
    assert plans.checked is True
    assert plans.adopted is False
    # A refusal the model cannot act on is the defect: it re-asks, the learner repeats itself, and the
    # turn either loops or reports an adoption that never happened.
    assert "revise_plan" in refusals[0], refusals[0]


async def test_fake_model_remember_note_survives_into_a_new_standalone_projection(
    db_session: AsyncSession,
) -> None:
    user = User()
    db_session.add(user)
    await db_session.flush()
    user_id = user.id
    await db_session.commit()
    factory = session_factory(db_session)
    lifecycle = RunLifecycle(
        session_factory=factory,
        wake_channel=InMemoryStudyEventBus(),
        live_chat=LiveChatHub(),
    )
    remembered = await lifecycle.create_study(
        user_id=user_id,
        message="Remember preference: show a concrete example first.",
    )

    await lifecycle.execute_run(remembered.run_id, RunControl(), FakeRunExecutor(delay_seconds=0))

    next_study = await lifecycle.create_study(user_id=user_id, message="Teach me transaction isolation")
    async with factory() as session:
        projection = await build_study_projection(
            session,
            run_id=next_study.run_id,
            system_prompt=TUTOR_SYSTEM_PROMPT,
        )

    assert projection is not None
    assert projection.snapshot.topic is None
    assert [note.observation for note in projection.snapshot.user_memory] == [
        "Prefer concrete examples before notation."
    ]


class _StubCanvas:
    async def apply_patch(
        self,
        command: PatchCommand,
        *,
        event_emitter: StudyWakeChannel,
    ) -> PatchResult:
        operation = command.operations[0]
        blocks = getattr(operation, "blocks", ())
        assert blocks
        block = blocks[0]
        return PatchResult(
            command_id=command.command_id,
            study_id=command.study_id,
            canvas_version=1,
            event_seq=1,
            blocks=(
                CommittedBlock(
                    id=uuid4(),
                    position=0,
                    type=block.type,
                    revision=1,
                    status="active",
                    semantic_label="A small note",
                    payload=block.model_dump(mode="json", exclude={"type", "source_refs"}),
                    source_refs=block.source_refs,
                ),
            ),
        )


class _StubInspector:
    async def inspect(self, *, study_id: UUID, block_ids: tuple[UUID, ...]) -> tuple[CanvasBlock, ...]:
        raise AssertionError("inspect_canvas was not expected")


class _StubMemory:
    async def remember_note(self, **_: object):
        raise AssertionError("remember_note was not expected")

    async def resolve_note(self, **_: object):
        raise AssertionError("resolve_note was not expected")


class _StubCoverage:
    async def mark_coverage(self, **_: object):
        raise AssertionError("mark_coverage was not expected")


class _StubPlans:
    pass


class _RejectingPlans:
    def __init__(self) -> None:
        self.checked = False
        self.adopted = False

    async def missing_acceptance(self, **_: object) -> str:
        self.checked = True
        return "refused"

    async def adopt(self, **_: object) -> object:
        self.adopted = True
        raise AssertionError("adopt must not run without user evidence")


def _composer_stub(_: list[ModelMessage], __: AgentInfo) -> ModelResponse:
    raise AssertionError("Composer was not expected")


def _planner_stub(_: list[ModelMessage], __: AgentInfo) -> ModelResponse:
    raise AssertionError("Planner was not expected")
