import asyncio
import json
from datetime import UTC, datetime
from typing import Any, Literal
from uuid import UUID, uuid4

import pytest
from httpx import AsyncClient
from pydantic_ai.messages import ModelMessage, ModelResponse, TextPart, ToolCallPart
from pydantic_ai.models.function import AgentInfo, DeltaToolCall, FunctionModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.agents.deps import (
    AgentServices,
    AppDeps,
    CancellationToken,
    CanvasDigestItem,
    CanvasRunState,
    StudySnapshot,
    ToolAvailability,
)
from app.agents.models import AgentModelBindings, ModelBinding
from app.agents.tutor.agent import tutor_agent
from app.canvas.models import CanvasBlock
from app.canvas.schemas import HeadingBlock, PlanBlock, PlanBlockItem
from app.canvas.service import CanvasInspectorService
from app.core.models import User
from app.core.wake_channel import InMemoryStudyEventBus, StudyWakeChannel
from app.library.service import get_library
from app.memory.service import MemoryService
from app.plans.service import CoverageService, PlanService
from app.runs.executor import (
    FakeRunExecutor,
    PydanticRunExecutor,
    RunExecutionContext,
    RunExecutionResult,
    RunPhaseSink,
    TextSink,
    ToolActivitySink,
    _current_user_prompt,
    _tool_return_count,
)
from app.runs.lifecycle import (
    LifecycleCanvasPatchService,
    LifecycleIllustrationService,
    RunLifecycle,
)
from app.runs.live_chat import LiveChatHub
from app.runs.models import Run, RunEvent
from app.runs.schemas import SendMessageCommand
from app.runs.tasks import RunControl
from app.sources.service import SourceService
from app.sources.storage import AssetStorage
from app.studies.models import Study
from app.studies.service import get_study_restore, rename_study

UNTITLED = "Untitled study"
FIRST_FAKE_HEADING = "A clear starting point"
SECOND_FAKE_HEADING = "Make it concrete"


def _factory(db_session: AsyncSession) -> async_sessionmaker[AsyncSession]:
    bind = db_session.bind
    assert bind is not None
    return async_sessionmaker(bind, expire_on_commit=False)


def _lifecycle(factory: async_sessionmaker[AsyncSession]) -> RunLifecycle:
    return RunLifecycle(
        session_factory=factory,
        wake_channel=InMemoryStudyEventBus(),
        live_chat=LiveChatHub(),
    )


async def _seed_user(db_session: AsyncSession) -> UUID:
    user = User()
    db_session.add(user)
    await db_session.flush()
    user_id = user.id
    await db_session.commit()
    return user_id


async def _signed_in_user(db_session: AsyncSession) -> UUID:
    user = await db_session.scalar(select(User))
    assert user is not None
    return user.id


async def _title(factory: async_sessionmaker[AsyncSession], study_id: UUID) -> str:
    async with factory() as session:
        study = await session.get(Study, study_id)
    assert study is not None
    return study.title


async def _title_events(factory: async_sessionmaker[AsyncSession], study_id: UUID) -> list[dict[str, Any]]:
    async with factory() as session:
        events = (
            await session.scalars(
                select(RunEvent)
                .where(RunEvent.study_id == study_id, RunEvent.kind == "study.updated")
                .order_by(RunEvent.event_seq)
            )
        ).all()
    return [event.payload for event in events]


async def test_a_new_study_is_untitled_whatever_the_first_message_says(
    db_session: AsyncSession,
) -> None:
    factory = _factory(db_session)
    lifecycle = _lifecycle(factory)
    user_id = await _seed_user(db_session)

    greeting = await lifecycle.create_study(user_id=user_id, message="hey")
    request = await lifecycle.create_study(user_id=user_id, message="Teach me commit ordering")

    assert await _title(factory, greeting.study_id) == UNTITLED
    assert await _title(factory, request.study_id) == UNTITLED


async def test_the_first_committed_heading_names_the_study(db_session: AsyncSession) -> None:
    factory = _factory(db_session)
    lifecycle = _lifecycle(factory)
    user_id = await _seed_user(db_session)
    created = await lifecycle.create_study(user_id=user_id, message="hey")

    await lifecycle.execute_run(created.run_id, RunControl(), FakeRunExecutor(delay_seconds=0))

    async with factory() as session:
        headings = (
            await session.scalars(
                select(CanvasBlock)
                .where(CanvasBlock.study_id == created.study_id, CanvasBlock.type == "heading")
                .order_by(CanvasBlock.position)
            )
        ).all()
    assert [block.payload["text"] for block in headings] == [FIRST_FAKE_HEADING, SECOND_FAKE_HEADING]
    assert await _title(factory, created.study_id) == FIRST_FAKE_HEADING
    # The study acquires its name in-band, so an open stream renames it without a refetch.
    assert await _title_events(factory, created.study_id) == [{"title": FIRST_FAKE_HEADING}]


class _TextOnlyExecutor:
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
        del context, services, event_emitter, cancellation, text_sink, tool_activity_sink, phase_sink
        return RunExecutionResult(assistant_text="Here is your plan.", model_messages=[], usage={})


@pytest.mark.parametrize(
    ("initial_title", "heading", "plan_status", "expected_title"),
    [
        (UNTITLED, None, "validated", "Transaction foundations"),
        ("My study", None, "validated", "My study"),
        (UNTITLED, "Start with transactions", "validated", "Start with transactions"),
        (UNTITLED, None, "drafting", UNTITLED),
    ],
)
async def test_completed_plan_only_run_names_study_without_overriding_custom_or_heading_title(
    db_session: AsyncSession,
    initial_title: str,
    heading: str | None,
    plan_status: Literal["drafting", "validated"],
    expected_title: str,
) -> None:
    factory = _factory(db_session)
    lifecycle = _lifecycle(factory)
    user_id = await _seed_user(db_session)
    created = await lifecycle.create_study(user_id=user_id, message="Plan transaction foundations")
    if initial_title != UNTITLED:
        await rename_study(
            session_factory=factory,
            wake_channel=InMemoryStudyEventBus(),
            user_id=user_id,
            study_id=created.study_id,
            title=initial_title,
        )
    plan = PlanBlock(
        status=plan_status,
        title="Drafting plan" if plan_status == "drafting" else "Transaction foundations",
        items=(
            PlanBlockItem(
                item_key="isolation",
                title="Isolation",
                objective="Explain transaction isolation.",
            ),
        ),
    )
    async with factory() as session, session.begin():
        study = await session.get(Study, created.study_id)
        assert study is not None
        study.canvas_version = 1 + int(heading is not None)
        session.add(
            CanvasBlock(
                study_id=created.study_id,
                position=0,
                type="plan",
                revision=1,
                status="active",
                semantic_label=plan.title,
                payload=plan.model_dump(mode="json"),
                created_by_run_id=created.run_id,
            )
        )
        if heading is not None:
            session.add(
                CanvasBlock(
                    study_id=created.study_id,
                    position=1,
                    type="heading",
                    revision=1,
                    status="active",
                    semantic_label=heading,
                    payload=HeadingBlock(level=1, text=heading).model_dump(mode="json"),
                    created_by_run_id=created.run_id,
                )
            )

    await lifecycle.execute_run(created.run_id, RunControl(), _TextOnlyExecutor())

    restore = await get_study_restore(
        session_factory=factory,
        live_chat=LiveChatHub(),
        user_id=user_id,
        study_id=created.study_id,
    )
    async with factory() as session:
        run = await session.get(Run, created.run_id)
        library = await get_library(session=session, user_id=user_id)
    assert run is not None and run.status == "completed"
    assert await _title(factory, created.study_id) == expected_title
    assert restore.title == expected_title
    assert next(study for study in library.studies if study.id == created.study_id).title == expected_title
    expected_events = (
        [{"title": expected_title}] if initial_title != UNTITLED or expected_title != UNTITLED else []
    )
    assert await _title_events(factory, created.study_id) == expected_events


async def test_a_second_heading_does_not_retitle_the_study(db_session: AsyncSession) -> None:
    factory = _factory(db_session)
    lifecycle = _lifecycle(factory)
    user_id = await _seed_user(db_session)
    created = await lifecycle.create_study(user_id=user_id, message="hey")
    await lifecycle.execute_run(created.run_id, RunControl(), FakeRunExecutor(delay_seconds=0))

    turn = await lifecycle.send_message(
        user_id=user_id,
        study_id=created.study_id,
        command=SendMessageCommand(content="Now go deeper", client_message_id=uuid4()),
    )
    assert turn.start_run_id is not None
    await lifecycle.execute_run(
        turn.start_run_id,
        RunControl(),
        PydanticRunExecutor(bindings=_bindings(heading="A completely different name")),
    )

    async with factory() as session:
        headings = (
            await session.scalars(
                select(RunEvent.payload).where(
                    RunEvent.study_id == created.study_id, RunEvent.kind == "canvas.patch"
                )
            )
        ).all()
    assert any("A completely different name" in json.dumps(payload) for payload in headings)
    assert await _title(factory, created.study_id) == FIRST_FAKE_HEADING
    assert await _title_events(factory, created.study_id) == [{"title": FIRST_FAKE_HEADING}]


async def test_a_heading_never_overwrites_a_study_that_already_has_a_name(
    db_session: AsyncSession,
) -> None:
    factory = _factory(db_session)
    lifecycle = _lifecycle(factory)
    user_id = await _seed_user(db_session)
    async with factory() as session, session.begin():
        study = Study(
            user_id=user_id,
            title="Isolation levels",
            language="en",
            canvas_version=0,
            last_activity_at=datetime.now(UTC),
        )
        session.add(study)
        await session.flush()
        run = Run(
            study_id=study.id,
            run_seq=1,
            trigger="lesson_start",
            status="running",
            model_messages=[],
            schema_version=1,
            started_at=datetime.now(UTC),
        )
        session.add(run)
        await session.flush()
        study_id, run_id = study.id, run.id

    await lifecycle.execute_run(run_id, RunControl(), FakeRunExecutor(delay_seconds=0))

    assert await _title(factory, study_id) == "Isolation levels"
    assert await _title_events(factory, study_id) == []


async def test_an_empty_canvas_asks_the_composition_to_open_with_a_heading(
    db_session: AsyncSession, tmp_path: Any
) -> None:
    briefs = await _briefs_for_digest(db_session, tmp_path, digest=())

    assert len(briefs) == 1
    assert _mentions_heading(briefs[0]["constraints"])


async def test_an_append_to_a_canvas_that_already_has_a_heading_carries_no_constraint(
    db_session: AsyncSession, tmp_path: Any
) -> None:
    briefs = await _briefs_for_digest(
        db_session, tmp_path, digest=(_digest_block("heading"),), canvas_version=4
    )

    assert len(briefs) == 1
    assert not _mentions_heading(briefs[0]["constraints"]), (
        "a canvas that already carries a heading must not be asked for a second title"
    )


async def test_a_canvas_holding_only_quick_blocks_is_still_asked_for_a_heading(
    db_session: AsyncSession, tmp_path: Any
) -> None:
    # quick_block commits before any composition and cannot emit a heading, so an emptiness test
    # would leave every study that opened with one nameless forever.
    briefs = await _briefs_for_digest(db_session, tmp_path, digest=(_digest_block("text"),), canvas_version=1)

    assert len(briefs) == 1
    assert _mentions_heading(briefs[0]["constraints"])


def _digest_block(block_type: str) -> CanvasDigestItem:
    return CanvasDigestItem(
        id=uuid4(),
        position=0,
        type=block_type,
        revision=1,
        status="active",
        section=None,
        semantic_label=block_type.title(),
    )


def _mentions_heading(constraints: object) -> bool:
    assert isinstance(constraints, list)
    return any("heading" in str(constraint) for constraint in constraints)


async def _briefs_for_digest(
    db_session: AsyncSession, tmp_path: Any, *, digest: tuple[Any, ...], canvas_version: int = 0
) -> list[dict[str, Any]]:
    factory = _factory(db_session)
    user_id = await _seed_user(db_session)
    captured: list[dict[str, Any]] = []

    def composer_fn(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        captured.append(
            json.loads((_current_user_prompt(messages) or "{}").split("\n<learner_memory>", 1)[0])
        )
        return ModelResponse(
            parts=[
                ToolCallPart(
                    tool_name=info.output_tools[0].name,
                    tool_call_id="done",
                    args={
                        "schema_version": 1,
                        "claimed_status": "completed",
                        "claimed_block_ids": [],
                        "claimed_failures": [],
                        "addressed_objectives": ["Teach the objective."],
                    },
                )
            ]
        )

    deps = AppDeps(
        study=StudySnapshot(
            study_id=uuid4(),
            user_id=user_id,
            topic_id=None,
            title=UNTITLED,
            language="en",
            canvas_version=canvas_version,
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
        services=_services(factory, tmp_path),
        run_id=uuid4(),
        cancellation=CancellationToken(asyncio.Event(), asyncio.Event()),
        event_emitter=InMemoryStudyEventBus(),
        composer_model=ModelBinding(model=FunctionModel(composer_fn), settings={"thinking": "low"}),
        planner_model=ModelBinding(model=FunctionModel(composer_fn), settings={"thinking": "xhigh"}),
        canvas=CanvasRunState(expected_canvas_version=canvas_version),
        tool_availability=ToolAvailability(topic_id=None, has_source=False),
    )
    await tutor_agent.run(
        "Teach me commit ordering",
        deps=deps,
        model=FunctionModel(_tutor_composing_once()),
    )
    return captured


def _tutor_composing_once():
    def tutor_fn(messages: list[ModelMessage], _: AgentInfo) -> ModelResponse:
        if _tool_return_count(messages, "compose_canvas") == 0:
            return ModelResponse(
                parts=[
                    ToolCallPart(
                        tool_name="compose_canvas",
                        tool_call_id="compose",
                        args={"brief": _brief()},
                    )
                ]
            )
        return ModelResponse(parts=[TextPart("The segment is on the canvas.")])

    return tutor_fn


def _brief() -> dict[str, Any]:
    return {
        "schema_version": 1,
        "objective": "Explain commit ordering.",
        "depth": "standard",
        "audience": {"level": "beginner", "language": "en"},
        "constraints": ["Stay concrete."],
        "style_contract": [],
        "block_count": {"minimum": 3, "maximum": 6},
        "plan_item": None,
        "focus_blocks": [],
        "source_policy": "general_knowledge",
        "grounding": [],
    }


def _services(factory: async_sessionmaker[AsyncSession], tmp_path: Any) -> AgentServices:
    bus = InMemoryStudyEventBus()
    return AgentServices(
        canvas=LifecycleCanvasPatchService(factory),
        canvas_inspector=CanvasInspectorService(factory),
        illustrations=LifecycleIllustrationService(factory),
        memory=MemoryService(session_factory=factory, wake_channel=bus),
        coverage=CoverageService(session_factory=factory, wake_channel=bus),
        plans=PlanService(session_factory=factory, wake_channel=bus),
        sources=SourceService(
            session_factory=factory,
            storage=AssetStorage(str(tmp_path)),
            grounding_token_budget=12_000,
        ),
    )


def _bindings(*, heading: str) -> AgentModelBindings:

    async def tutor_stream(messages: list[ModelMessage], _: AgentInfo):
        if _tool_return_count(messages, "compose_canvas") == 0:
            yield {
                0: DeltaToolCall(
                    name="compose_canvas",
                    json_args=json.dumps({"brief": _brief()}),
                    tool_call_id="compose",
                )
            }
            return
        yield "The canvas grew."

    def composer_fn(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        if _tool_return_count(messages, "apply_canvas_patch") == 0:
            return ModelResponse(
                parts=[
                    ToolCallPart(
                        tool_name="apply_canvas_patch",
                        tool_call_id="patch",
                        args={
                            "operations": [
                                {
                                    "op": "append",
                                    "blocks": [
                                        {"type": "heading", "level": 1, "text": heading},
                                        {
                                            "type": "text",
                                            "content": "The deeper cut starts here.",
                                            "style": "default",
                                        },
                                        {
                                            "type": "key_points",
                                            "title": "Keep in view",
                                            "items": [{"text": "Order is causal.", "icon": None}],
                                        },
                                    ],
                                }
                            ]
                        },
                    )
                ]
            )
        return ModelResponse(
            parts=[
                ToolCallPart(
                    tool_name=info.output_tools[0].name,
                    tool_call_id="done",
                    args={
                        "schema_version": 1,
                        "claimed_status": "completed",
                        "claimed_block_ids": [],
                        "claimed_failures": [],
                        "addressed_objectives": ["Went deeper."],
                    },
                )
            ]
        )

    stub = FunctionModel(composer_fn)
    return AgentModelBindings(
        tutor=ModelBinding(
            model=FunctionModel(stream_function=tutor_stream, model_name="scripted-tutor"),
            settings={"thinking": False},
        ),
        composer=ModelBinding(model=stub, settings={"thinking": "low"}),
        planner=ModelBinding(model=stub, settings={"thinking": "xhigh"}),
        illustrator=ModelBinding(model=stub, settings={"thinking": "high"}),
    )


async def test_a_learner_rename_replaces_the_title_and_announces_it(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    factory = _factory(db_session)
    user_id = await _signed_in_user(db_session)
    async with factory() as session, session.begin():
        study = Study(
            user_id=user_id,
            title=UNTITLED,
            language="en",
            canvas_version=0,
            last_activity_at=datetime.now(UTC),
        )
        session.add(study)
        await session.flush()
        study_id = study.id

    response = await client.patch(f"/studies/{study_id}", json={"title": "  Commit ordering  "})

    assert response.status_code == 200
    assert response.json() == {"id": str(study_id), "title": "Commit ordering"}
    assert await _title(factory, study_id) == "Commit ordering"
    # study.updated already exists and the reducer already applies it, so an open tab renames in band.
    assert await _title_events(factory, study_id) == [{"title": "Commit ordering"}]


async def test_a_blank_rename_is_rejected_and_leaves_the_title_alone(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    factory = _factory(db_session)
    user_id = await _signed_in_user(db_session)
    async with factory() as session, session.begin():
        study = Study(
            user_id=user_id,
            title="Isolation levels",
            language="en",
            canvas_version=0,
            last_activity_at=datetime.now(UTC),
        )
        session.add(study)
        await session.flush()
        study_id = study.id

    response = await client.patch(f"/studies/{study_id}", json={"title": "   "})

    assert response.status_code == 422
    assert await _title(factory, study_id) == "Isolation levels"
    assert await _title_events(factory, study_id) == []


async def test_a_renamed_study_is_never_retitled_by_the_heading_it_teaches(
    db_session: AsyncSession,
) -> None:
    # The name the learner chose outranks the name the model would have picked.
    factory = _factory(db_session)
    lifecycle = _lifecycle(factory)
    user_id = await _seed_user(db_session)
    created = await lifecycle.create_study(user_id=user_id, message="hey")

    await rename_study(
        session_factory=factory,
        wake_channel=InMemoryStudyEventBus(),
        user_id=user_id,
        study_id=created.study_id,
        title="My own name for this",
    )
    await lifecycle.execute_run(created.run_id, RunControl(), FakeRunExecutor(delay_seconds=0))

    assert await _title(factory, created.study_id) == "My own name for this"
    assert await _title_events(factory, created.study_id) == [{"title": "My own name for this"}]


async def test_renaming_another_users_study_is_a_not_found(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    factory = _factory(db_session)
    stranger_id = await _seed_user(db_session)
    async with factory() as session, session.begin():
        study = Study(
            user_id=stranger_id,
            title="Not yours",
            language="en",
            canvas_version=0,
            last_activity_at=datetime.now(UTC),
        )
        session.add(study)
        await session.flush()
        study_id = study.id

    response = await client.patch(f"/studies/{study_id}", json={"title": "Mine now"})

    assert response.status_code == 404
    assert await _title(factory, study_id) == "Not yours"
