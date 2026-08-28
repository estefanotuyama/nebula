import asyncio
import json
from datetime import UTC, datetime, timedelta
from typing import Any, cast
from uuid import UUID, uuid4

import pytest
from pydantic import ValidationError
from pydantic_ai.messages import (
    ModelMessage,
    ModelMessagesTypeAdapter,
    ModelRequest,
    ModelResponse,
    TextPart,
    ToolCallPart,
    ToolReturnPart,
    UserPromptPart,
)
from pydantic_ai.models.function import AgentInfo, FunctionModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.agents.deps import (
    AgentServices,
    AppDeps,
    CancellationToken,
    CanvasRunState,
    CanvasSectionDigest,
    StudySnapshot,
    ToolAvailability,
)
from app.agents.models import ModelBinding
from app.agents.tutor.agent import SOURCE_TOOL_NAMES, TOPIC_TOOL_NAMES, tutor_agent
from app.agents.tutor.prompts import TUTOR_SYSTEM_PROMPT
from app.agents.tutor.schemas import CanvasInspection, InspectCanvasArgs
from app.canvas.models import CanvasBlock
from app.canvas.schemas import CommittedBlock, PatchCommand, PatchResult
from app.canvas.service import CanvasInspectorService
from app.core.models import User
from app.core.wake_channel import InMemoryStudyEventBus, StudyWakeChannel
from app.memory.models import LearnerNote
from app.memory.service import (
    LANGUAGE_NOTE_KEY,
    USER_MEMORY_INJECTION_CAP,
    MemoryService,
    rank_notes,
)
from app.plans.schemas import AdoptionReceipt, LessonLaunch
from app.runs.commands import RunCommands
from app.runs.executor import (
    FakeRunExecutor,
    RunExecutionContext,
    RunExecutionResult,
    RunPhaseSink,
    TextSink,
    ToolActivitySink,
    _tool_return_count,
)
from app.runs.lifecycle import RunLifecycle
from app.runs.live_chat import LiveChatHub
from app.runs.models import Run, RunEvent
from app.runs.tasks import RunControl
from app.studies.models import UNDETERMINED_LANGUAGE, Study, StudyMessage
from app.studies.projection import (
    PROJECTION_TOKEN_BUDGET,
    RECENT_TURN_TOKEN_BUDGET,
    STALE_TOOL_RESULT_CHAR_LIMIT,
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


def test_collapsed_digest_sections_say_what_those_blocks_taught() -> None:
    """§3 collapse is 'blocks 03-18: prerequisites + worked example': ids leave, the teaching
    residue stays. The old CanvasSectionDigest kept count, types and the heading, so a later turn
    had no owner for what those twenty blocks taught, and inspect_canvas takes ids only.
    """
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
    sections = [entry for entry in digest if entry.kind == "section"]

    assert sections, "a 61-block canvas must collapse something"
    assert "id" not in CanvasSectionDigest.model_fields
    first = sections[0]
    assert first.semantic_labels, "a collapsed region with no labels is the no-teaching-residue path"
    assert first.semantic_labels == tuple(
        "First section" if position == 0 else f"Block {position}"
        for position in range(first.start_position, first.end_position + 1)
    )


async def test_inspect_canvas_returns_a_current_block_the_digest_no_longer_lists(
    db_session: AsyncSession,
) -> None:
    """Collapse drops ids from the window; inspect still keys off study membership. A digest
    gate would make thread_summary.relevant_block_ids unusable after the region they name folds.
    revise_canvas uses this same inspect."""
    user_id, study_id, run_id, _ = await seed_study_and_run(db_session)
    collapsed_id = uuid4()
    rows: list[tuple[UUID, int, str, int, str, str]] = []
    for position in range(61):
        block_id = collapsed_id if position == 0 else uuid4()
        block_type = "heading" if position in {0, 25} else "text"
        label = (
            "First section" if position == 0 else "Second section" if position == 25 else f"Block {position}"
        )
        db_session.add(
            CanvasBlock(
                id=block_id,
                study_id=study_id,
                position=position,
                type=block_type,
                revision=1,
                status="active",
                semantic_label=label,
                payload={"content": f"Payload {position}."},
                source_refs=None,
            )
        )
        rows.append((block_id, position, block_type, 1, "active", label))
    await db_session.commit()
    digest = _canvas_digest(tuple(rows))
    digest_ids = {entry.id for entry in digest if entry.kind == "block"}
    assert collapsed_id not in digest_ids

    returns: list[object] = []

    def tutor_function(messages: list[ModelMessage], _: AgentInfo) -> ModelResponse:
        inspected = _tool_returns(messages, "inspect_canvas")
        if not inspected:
            return ModelResponse(
                parts=[
                    ToolCallPart(
                        tool_name="inspect_canvas",
                        tool_call_id="look",
                        args={"request": {"block_ids": [str(collapsed_id)]}},
                    )
                ]
            )
        returns.extend(inspected)
        return ModelResponse(parts=[TextPart(content="Recovered.")])

    deps = AppDeps(
        study=StudySnapshot(
            study_id=study_id,
            user_id=user_id,
            topic_id=None,
            title="Collapsed inspect",
            language="en",
            canvas_version=61,
            current_date=datetime.now(UTC).date(),
            thread_summary=None,
            source_manifest=(),
            user_memory=(),
            topic_memory=(),
            topic=None,
            canvas_digest=digest,
            interaction_signals=(),
            pinned_block=None,
        ),
        services=AgentServices(
            canvas=cast(Any, _StubCanvas()),
            canvas_inspector=CanvasInspectorService(session_factory(db_session)),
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
        canvas=CanvasRunState(expected_canvas_version=61),
        tool_availability=ToolAvailability(topic_id=None, has_source=False),
    )

    result = await tutor_agent.run(
        "Look at the first example.",
        deps=deps,
        model=FunctionModel(tutor_function),
    )

    assert result.output == "Recovered."
    assert len(returns) == 1
    assert isinstance(returns[0], CanvasInspection)
    inspected_block = returns[0].blocks[0]
    assert inspected_block.id == collapsed_id
    assert inspected_block.payload == {"content": "Payload 0."}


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


async def test_a_studys_audience_language_comes_from_user_memory_not_the_creation_literal(
    db_session: AsyncSession,
) -> None:
    """Spec §3 puts language in user memory, and nothing else in the backend records it. A projection
    that reads the studies column hands three sub-agents whatever the creation site wrote, which every
    creation site writes as a placeholder no standard defines."""
    user = User()
    db_session.add(user)
    await db_session.commit()
    factory = session_factory(db_session)
    created = await RunCommands(session_factory=factory, wake_channel=RecordingWake()).create_study(
        user_id=user.id,
        message="me ensina derivadas parciais",
    )

    async with factory() as session:
        projection = await build_study_projection(
            session, run_id=created.run_id, system_prompt=TUTOR_SYSTEM_PROMPT
        )
    assert projection is not None
    assert projection.snapshot.language == UNDETERMINED_LANGUAGE, (
        "an unrecorded language must reach the frame as a word the prompts own a rule for, "
        f"never as a locale nothing defines: got {projection.snapshot.language!r}"
    )

    db_session.add(
        LearnerNote(
            user_id=user.id,
            scope="user",
            topic_id=None,
            concept_key=LANGUAGE_NOTE_KEY,
            kind="preference",
            observation="Brazilian Portuguese (pt-BR)",
            basis="stated",
            status="active",
            evidence_refs=[],
            last_observed_at=datetime.now(UTC),
        )
    )
    await db_session.commit()

    async with factory() as session:
        projection = await build_study_projection(
            session, run_id=created.run_id, system_prompt=TUTOR_SYSTEM_PROMPT
        )
    assert projection is not None
    assert projection.snapshot.language == "Brazilian Portuguese (pt-BR)", (
        "the reserved user-memory note is the only place the Tutor can record a language"
    )


async def test_the_language_note_survives_a_full_user_memory_cap(db_session: AsyncSession) -> None:
    """The injected notes are ranked and capped at ten. The audience language must be resolved from
    every active user note, or a learner with a busy memory silently loses their language."""
    user_id, _study_id, run_id, _ = await seed_study_and_run(db_session)
    db_session.add(
        LearnerNote(
            user_id=user_id,
            scope="user",
            topic_id=None,
            concept_key=LANGUAGE_NOTE_KEY,
            kind="preference",
            observation="Brazilian Portuguese (pt-BR)",
            basis="stated",
            status="active",
            evidence_refs=[],
            last_observed_at=datetime.now(UTC) - timedelta(days=30),
        )
    )
    for index in range(USER_MEMORY_INJECTION_CAP + 2):
        db_session.add(
            LearnerNote(
                user_id=user_id,
                scope="user",
                topic_id=None,
                concept_key=f"struggle_{index}",
                kind="struggle",
                observation=f"Struggles with topic {index}.",
                basis="inferred",
                status="active",
                evidence_refs=[],
                last_observed_at=datetime.now(UTC),
            )
        )
    await db_session.commit()

    projection = await build_study_projection(db_session, run_id=run_id, system_prompt=TUTOR_SYSTEM_PROMPT)

    assert projection is not None
    assert len(projection.snapshot.user_memory) == USER_MEMORY_INJECTION_CAP
    assert LANGUAGE_NOTE_KEY not in {note.concept_key for note in projection.snapshot.user_memory}
    assert projection.snapshot.language == "Brazilian Portuguese (pt-BR)"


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


async def test_stale_inspect_and_source_reads_do_not_eat_the_recent_turn_tail(
    db_session: AsyncSession,
) -> None:
    """Historical inspect_canvas / read_source_pages used to splice and persist verbatim.

    The newest completed run is always kept, so one unbounded dump occupied the entire 6k
    recent-turn budget and dropped every earlier learner turn. Spec §3 forbids stale raw
    tool results in the window; §4.2 size-bounds them in storage.
    """
    user = User()
    db_session.add(user)
    await db_session.flush()
    study = Study(
        user_id=user.id,
        title="Stale tool results",
        language="en",
        canvas_version=0,
        last_activity_at=datetime.now(UTC),
    )
    db_session.add(study)
    await db_session.flush()
    earlier = _completed_chat_turn("EARLIER_LEARNER_TURN")
    inspect_marker = "STALE_INSPECT_PAYLOAD"
    source_marker = "STALE_SOURCE_PAGE"
    huge = _completed_stale_tool_turn(
        user_text="show me that block and page",
        inspect_text=inspect_marker * 3_000,
        source_text=source_marker * 3_000,
    )
    huge_chars = json.dumps(huge, separators=(",", ":"))
    assert (len(huge_chars) + 3) // 4 > RECENT_TURN_TOKEN_BUDGET
    assert len(inspect_marker * 3_000) > STALE_TOOL_RESULT_CHAR_LIMIT
    assert len(source_marker * 3_000) > STALE_TOOL_RESULT_CHAR_LIMIT

    earlier_run = Run(
        study_id=study.id,
        run_seq=1,
        trigger="message",
        status="completed",
        model_messages=earlier,
        schema_version=1,
        completed_at=datetime.now(UTC),
    )
    huge_run = Run(
        study_id=study.id,
        run_seq=2,
        trigger="message",
        status="completed",
        model_messages=huge,
        schema_version=1,
        completed_at=datetime.now(UTC),
    )
    current = Run(
        study_id=study.id,
        run_seq=3,
        trigger="message",
        status="running",
        model_messages=[],
        schema_version=1,
        started_at=datetime.now(UTC),
    )
    db_session.add_all([earlier_run, huge_run, current])
    await db_session.flush()
    db_session.add_all(
        [
            StudyMessage(
                study_id=study.id,
                seq=1,
                run_id=earlier_run.id,
                role="user",
                content="EARLIER_LEARNER_TURN",
            ),
            StudyMessage(
                study_id=study.id,
                seq=2,
                run_id=huge_run.id,
                role="user",
                content="show me that block and page",
            ),
        ]
    )
    await db_session.commit()

    factory = session_factory(db_session)
    lifecycle = RunLifecycle(
        session_factory=factory,
        wake_channel=InMemoryStudyEventBus(),
        live_chat=LiveChatHub(),
    )
    created = await lifecycle.create_study(user_id=user.id, message="persist bound")
    await lifecycle.execute_run(
        created.run_id,
        RunControl(),
        _FixedMessagesExecutor(huge),
    )
    projection = await build_study_projection(
        db_session,
        run_id=current.id,
        system_prompt=TUTOR_SYSTEM_PROMPT,
    )

    assert projection is not None
    history = ModelMessagesTypeAdapter.dump_json(list(projection.message_history)).decode()
    assert "EARLIER_LEARNER_TURN" in history
    assert inspect_marker not in history
    assert source_marker not in history
    assert history.count('"tool_name":"inspect_canvas"') % 2 == 0
    assert history.count('"tool_name":"read_source_pages"') % 2 == 0
    async with factory() as session:
        stored = await session.get(Run, created.run_id)
    assert stored is not None
    stored_json = json.dumps(stored.model_messages)
    assert inspect_marker not in stored_json
    assert source_marker not in stored_json


async def test_filtered_toolset_hides_topic_tools_and_rechecks_after_state_change() -> None:
    study_id = uuid4()
    user_id = uuid4()
    run_id = uuid4()
    availability = ToolAvailability(topic_id=None, has_source=False)
    seen_tools: list[set[str]] = []

    def tutor_function(_: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        seen_tools.append({tool.name for tool in info.function_tools})
        if len(seen_tools) == 1:
            availability.topic_id = uuid4()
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
        tool_availability=ToolAvailability(topic_id=None, has_source=False),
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


async def test_adopting_a_plan_makes_start_lesson_usable_in_the_same_turn() -> None:
    """adopt_plan un-filters start_lesson, whose Topic gate reads the projection snapshot bound before
    the adoption existed. PROMPTING.md §6: the model never sees a tool it can't use -- and the tool it
    is shown here contradicts the receipt it has just read, which carries the very Topic id."""
    topic_id = uuid4()
    plans = _AdoptingPlans(topic_id)
    deps = AppDeps(
        study=StudySnapshot(
            study_id=uuid4(),
            user_id=uuid4(),
            topic_id=None,
            title="Adopt then start",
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
        tool_availability=ToolAvailability(topic_id=None, has_source=False),
    )
    offered: list[set[str]] = []

    def tutor_function(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        offered.append({tool.name for tool in info.function_tools})
        if _tool_return_count(messages, "adopt_plan") == 0:
            return ModelResponse(
                parts=[
                    ToolCallPart(
                        tool_name="adopt_plan",
                        tool_call_id="adopt",
                        args={"request": {"plan_id": str(uuid4()), "expected_version": 1}},
                    )
                ]
            )
        if _tool_return_count(messages, "start_lesson") == 0:
            return ModelResponse(
                parts=[
                    ToolCallPart(
                        tool_name="start_lesson",
                        tool_call_id="start",
                        args={"request": {"plan_item_id": None}},
                    )
                ]
            )
        return ModelResponse(parts=[TextPart(content="Your first lesson is open.")])

    result = await tutor_agent.run(
        "Accept it and start the first lesson.",
        deps=deps,
        model=FunctionModel(tutor_function),
    )

    assert result.output == "Your first lesson is open."
    assert "start_lesson" in offered[1], "adopt_plan is what reveals it; that part already works"
    launch = _tool_returns(result.all_messages(), "start_lesson")
    assert launch and isinstance(launch[0], LessonLaunch), (
        f"the revealed tool must resolve the Topic the receipt just named: {launch}"
    )
    assert plans.started_topic_ids == [topic_id]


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


class _AdoptingPlans:
    def __init__(self, topic_id: UUID) -> None:
        self.topic_id = topic_id
        self.started_topic_ids: list[UUID] = []

    async def missing_acceptance(self, **_: object) -> None:
        return None

    async def adopt(self, **kwargs: Any) -> AdoptionReceipt:
        return AdoptionReceipt(
            plan_id=kwargs["plan_id"],
            version=kwargs["version"],
            topic_id=self.topic_id,
            study_id=kwargs["study_id"],
            plan_item_id=None,
            event_seq=1,
        )

    async def start_lesson(self, **kwargs: Any) -> LessonLaunch:
        topic_id = kwargs["topic_id"]
        self.started_topic_ids.append(topic_id)
        study_id = uuid4()
        return LessonLaunch(
            topic_id=topic_id,
            study_id=study_id,
            plan_item_id=None,
            run_id=uuid4(),
            route=f"/studies/{study_id}",
        )


def _tool_returns(messages: list[ModelMessage], tool_name: str) -> list[object]:
    return [
        part.content
        for message in messages
        if isinstance(message, ModelRequest)
        for part in message.parts
        if isinstance(part, ToolReturnPart) and part.tool_name == tool_name
    ]


class _FixedMessagesExecutor:
    def __init__(self, model_messages: list[dict[str, object]]) -> None:
        self._model_messages = model_messages

    async def execute(
        self,
        context: RunExecutionContext,
        *,
        services: AgentServices,
        event_emitter: StudyWakeChannel,
        cancellation: CancellationToken,
        text_sink: TextSink,
        tool_activity_sink: ToolActivitySink,
        phase_sink: RunPhaseSink,
    ) -> RunExecutionResult:
        del context, services, event_emitter, cancellation, tool_activity_sink, phase_sink
        await text_sink("done")
        return RunExecutionResult(
            assistant_text="done",
            model_messages=self._model_messages,
            usage={},
        )


def _completed_chat_turn(marker: str) -> list[dict[str, object]]:
    return json.loads(
        ModelMessagesTypeAdapter.dump_json(
            [
                ModelRequest(parts=[UserPromptPart(content=marker)]),
                ModelResponse(parts=[TextPart(content=f"{marker} answer")]),
            ]
        ).decode()
    )


def _completed_stale_tool_turn(
    *,
    user_text: str,
    inspect_text: str,
    source_text: str,
) -> list[dict[str, object]]:
    inspect_id = str(uuid4())
    source_id = str(uuid4())
    return json.loads(
        ModelMessagesTypeAdapter.dump_json(
            [
                ModelRequest(parts=[UserPromptPart(content=user_text)]),
                ModelResponse(
                    parts=[
                        ToolCallPart(
                            tool_name="inspect_canvas",
                            tool_call_id="look",
                            args={"request": {"block_ids": [inspect_id]}},
                        )
                    ]
                ),
                ModelRequest(
                    parts=[
                        ToolReturnPart(
                            tool_name="inspect_canvas",
                            tool_call_id="look",
                            content={
                                "kind": "canvas_inspection",
                                "blocks": [
                                    {
                                        "id": inspect_id,
                                        "position": 0,
                                        "type": "text",
                                        "revision": 1,
                                        "status": "active",
                                        "semantic_label": "Huge block",
                                        "payload": {"content": inspect_text},
                                        "source_refs": [],
                                    }
                                ],
                            },
                        )
                    ]
                ),
                ModelResponse(
                    parts=[
                        ToolCallPart(
                            tool_name="read_source_pages",
                            tool_call_id="read",
                            args={"request": {"source_id": source_id, "pages": [1]}},
                        )
                    ]
                ),
                ModelRequest(
                    parts=[
                        ToolReturnPart(
                            tool_name="read_source_pages",
                            tool_call_id="read",
                            content={
                                "kind": "source_pages",
                                "source_id": source_id,
                                "filename": "deck.pptx",
                                "page_count": 1,
                                "pages": [
                                    {
                                        "number": 1,
                                        "title": None,
                                        "text": source_text,
                                        "notes": None,
                                        "token_count": (len(source_text) + 3) // 4,
                                    }
                                ],
                                "missing_pages": [],
                            },
                        )
                    ]
                ),
                ModelResponse(parts=[TextPart(content="Here is what that page said.")]),
            ]
        ).decode()
    )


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
