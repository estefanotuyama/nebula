import asyncio
import json
from uuid import UUID, uuid4

from pydantic_ai import ModelRequest
from pydantic_ai.messages import (
    ModelMessage,
    ModelMessagesTypeAdapter,
    ModelResponse,
    ToolCallPart,
    ToolReturnPart,
    UserPromptPart,
)
from pydantic_ai.models.function import (
    AgentInfo,
    DeltaThinkingPart,
    DeltaToolCall,
    FunctionDef,
    FunctionModel,
    StreamFunctionDef,
)
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.agents.composer.schemas import CompositionReport
from app.agents.deps import AgentServices, CancellationToken
from app.agents.models import AgentModelBindings, ModelBinding
from app.agents.tutor.prompts import TUTOR_SYSTEM_PROMPT
from app.canvas.models import CanvasBlock
from app.core.exceptions import CancellationRequestedError
from app.core.models import User
from app.core.wake_channel import InMemoryStudyEventBus, StudyWakeChannel
from app.runs.executor import (
    FakeRunExecutor,
    PydanticRunExecutor,
    RunExecutionContext,
    RunExecutionResult,
    RunPhaseSink,
    TextSink,
    ToolActivitySink,
)
from app.runs.lifecycle import RunLifecycle
from app.runs.live_chat import LiveChatHub
from app.runs.models import Run, RunEvent
from app.runs.schemas import SendMessageCommand
from app.runs.stream import StudyEventStreamer
from app.runs.tasks import RunControl
from app.studies.models import StudyMessage
from app.studies.projection import StudyProjection, build_study_projection
from app.studies.service import get_study_restore


def session_factory(db_session: AsyncSession) -> async_sessionmaker[AsyncSession]:
    bind = db_session.bind
    assert bind is not None
    return async_sessionmaker(bind, expire_on_commit=False)


async def seed_user(db_session: AsyncSession) -> UUID:
    user = User()
    db_session.add(user)
    await db_session.flush()
    user_id = user.id
    await db_session.commit()
    return user_id


class _SinkThenStopExecutor:
    def __init__(self, text: str, *, error: BaseException) -> None:
        self._text = text
        self._error = error
        self.started = asyncio.Event()
        self.release = asyncio.Event()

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
        await text_sink(self._text)
        self.started.set()
        await self.release.wait()
        raise self._error


def _learner_turns(projection: StudyProjection) -> list[str]:
    texts: list[str] = []
    for message in projection.message_history[1:]:
        if not isinstance(message, ModelRequest):
            continue
        texts.extend(
            part.content
            for part in message.parts
            if isinstance(part, UserPromptPart)
            and isinstance(part.content, str)
            and not part.content.startswith("<study_context>")
        )
    return texts


async def test_tutor_reasoning_stream_sets_phase_without_exposing_content(
    db_session: AsyncSession,
) -> None:
    user_id = await seed_user(db_session)
    factory = session_factory(db_session)
    live_chat = LiveChatHub()
    lifecycle = RunLifecycle(
        session_factory=factory,
        wake_channel=InMemoryStudyEventBus(),
        live_chat=live_chat,
    )
    created = await lifecycle.create_study(user_id=user_id, message="Explain mutexes")
    reasoning_yielded = asyncio.Event()
    release_response = asyncio.Event()

    async def tutor_stream(messages: list[ModelMessage], _: AgentInfo):
        del messages
        yield {0: DeltaThinkingPart(content="Private chain of thought")}
        reasoning_yielded.set()
        await release_response.wait()
        yield "Visible answer"

    executor = PydanticRunExecutor(bindings=_bindings(tutor_stream=tutor_stream))
    execution = asyncio.create_task(lifecycle.execute_run(created.run_id, RunControl(), executor))
    try:
        await asyncio.wait_for(reasoning_yielded.wait(), timeout=2)
        snapshot = live_chat.snapshot(created.run_id)
        assert snapshot.phase == "thinking"
        assert snapshot.text == ""
    finally:
        release_response.set()
        await execution

    async with factory() as session:
        assistant = await session.scalar(
            select(StudyMessage).where(
                StudyMessage.run_id == created.run_id,
                StudyMessage.role == "assistant",
            )
        )
    assert assistant is not None
    assert assistant.content == "Visible answer"


async def test_tutor_delegates_two_patches_and_persists_receipt_truth_and_nested_usage(
    db_session: AsyncSession,
) -> None:
    user_id = await seed_user(db_session)
    factory = session_factory(db_session)
    lifecycle = RunLifecycle(
        session_factory=factory,
        wake_channel=InMemoryStudyEventBus(),
        live_chat=LiveChatHub(),
    )
    created = await lifecycle.create_study(user_id=user_id, message="Teach me transaction locks")

    await lifecycle.execute_run(
        created.run_id,
        RunControl(),
        FakeRunExecutor(delay_seconds=0),
    )

    async with factory() as session:
        run = await session.get(Run, created.run_id)
        blocks = tuple(
            (
                await session.scalars(
                    select(CanvasBlock)
                    .where(CanvasBlock.study_id == created.study_id)
                    .order_by(CanvasBlock.position)
                )
            ).all()
        )
        events = tuple(
            (
                await session.scalars(
                    select(RunEvent).where(RunEvent.study_id == created.study_id).order_by(RunEvent.event_seq)
                )
            ).all()
        )

    assert run is not None
    assert run.status == "completed"
    assert run.usage is not None
    assert run.usage["requests"] == 5
    assert run.usage["tool_calls"] == 3
    assert [event.kind for event in events].count("canvas.patch") == 2
    assert [event.event_seq for event in events] == list(range(1, len(events) + 1))

    messages = ModelMessagesTypeAdapter.validate_python(run.model_messages)
    assert _tool_call_count(messages, "compose_canvas") == 1
    report = CompositionReport.model_validate(_tool_return(messages, "compose_canvas").content)
    assert report.status == "completed"
    assert report.failures == ()
    assert report.block_ids == tuple(block.id for block in blocks)
    assert report.canvas_version == 2


async def test_composer_commits_and_streams_a_mixed_segment_with_a_server_sampled_chart(
    db_session: AsyncSession,
) -> None:
    user_id = await seed_user(db_session)
    factory = session_factory(db_session)
    lifecycle = RunLifecycle(
        session_factory=factory,
        wake_channel=InMemoryStudyEventBus(),
        live_chat=LiveChatHub(),
    )
    created = await lifecycle.create_study(user_id=user_id, message="Teach me quadratic growth")

    async def tutor_stream(messages: list[ModelMessage], _: AgentInfo):
        if _tool_return_count(messages, "compose_canvas") == 0:
            yield {
                0: DeltaToolCall(
                    name="compose_canvas",
                    json_args=json.dumps({"brief": _compose_brief()}),
                    tool_call_id="mixed-compose",
                )
            }
            return
        yield "The segment is on the canvas."

    def composer_function(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        if _tool_return_count(messages, "apply_canvas_patch") == 0:
            return ModelResponse(
                parts=[
                    ToolCallPart(
                        tool_name="apply_canvas_patch",
                        tool_call_id="mixed-patch",
                        args={
                            "operations": [
                                {
                                    "op": "append",
                                    "blocks": [
                                        {"type": "heading", "level": 2, "text": "Quadratic growth"},
                                        {
                                            "type": "text",
                                            "content": "Each step compounds the previous increase.",
                                            "style": "default",
                                        },
                                        {
                                            "type": "chart",
                                            "chart_type": "function",
                                            "series": [
                                                {
                                                    "label": "x squared",
                                                    "expression": "x ** 2",
                                                    "domain": {"start": 0, "end": 2, "samples": 3},
                                                }
                                            ],
                                        },
                                    ],
                                }
                            ]
                        },
                    )
                ]
            )
        return _completion_call(info)

    await lifecycle.execute_run(
        created.run_id,
        RunControl(),
        PydanticRunExecutor(
            bindings=_bindings(
                tutor_stream=tutor_stream,
                composer_function=composer_function,
            )
        ),
    )

    async with factory() as session:
        blocks = tuple(
            (
                await session.scalars(
                    select(CanvasBlock)
                    .where(CanvasBlock.study_id == created.study_id)
                    .order_by(CanvasBlock.position)
                )
            ).all()
        )
        patch_event = await session.scalar(
            select(RunEvent).where(
                RunEvent.study_id == created.study_id,
                RunEvent.kind == "canvas.patch",
            )
        )
        activity_event = await session.scalar(
            select(RunEvent).where(
                RunEvent.study_id == created.study_id,
                RunEvent.kind == "tool.activity",
            )
        )

    assert [block.type for block in blocks] == ["heading", "text", "chart"]
    assert blocks[2].payload["series"] == [
        {
            "label": "x squared",
            "points": [{"x": 0.0, "y": 0.0}, {"x": 1.0, "y": 1.0}, {"x": 2.0, "y": 4.0}],
            "expression": "x ** 2",
            "domain": {"start": 0.0, "end": 2.0, "samples": 3},
        }
    ]
    assert activity_event is not None
    assert activity_event.payload == {
        "run_id": str(created.run_id),
        "tool_name": "compose_canvas",
    }
    assert patch_event is not None
    operations = patch_event.payload["operations"]
    assert isinstance(operations, list)
    assert [block["type"] for block in operations[0]["blocks"]] == ["heading", "text", "chart"]


async def test_third_quick_block_returns_structured_error_without_committing(
    db_session: AsyncSession,
) -> None:
    user_id = await seed_user(db_session)
    factory = session_factory(db_session)
    lifecycle = RunLifecycle(
        session_factory=factory,
        wake_channel=InMemoryStudyEventBus(),
        live_chat=LiveChatHub(),
    )
    created = await lifecycle.create_study(user_id=user_id, message="Add three tiny notes")

    async def tutor_stream(messages: list[ModelMessage], _: AgentInfo):
        returns = _tool_return_count(messages, "quick_block")
        if returns < 3:
            yield {
                0: DeltaToolCall(
                    name="quick_block",
                    json_args=json.dumps(
                        {
                            "block": {
                                "type": "text",
                                "content": f"Quick note {returns + 1}",
                                "style": "default",
                            }
                        }
                    ),
                    tool_call_id=f"quick-{returns + 1}",
                )
            }
            return
        yield "Two quick notes are enough; the third was not committed."

    executor = PydanticRunExecutor(bindings=_bindings(tutor_stream=tutor_stream))
    await lifecycle.execute_run(created.run_id, RunControl(), executor)

    async with factory() as session:
        run = await session.get(Run, created.run_id)
        blocks = tuple(
            (
                await session.scalars(
                    select(CanvasBlock)
                    .where(CanvasBlock.study_id == created.study_id)
                    .order_by(CanvasBlock.position)
                )
            ).all()
        )

    assert run is not None and run.status == "completed"
    assert len(blocks) == 2
    messages = ModelMessagesTypeAdapter.validate_python(run.model_messages)
    quick_returns = _tool_returns(messages, "quick_block")
    assert len(quick_returns) == 3
    # The model cannot recover from a bare conflict naming an internal PatchOrigin literal.
    assert quick_returns[-1].content == {
        "kind": "tool_error",
        "code": "quick_block_limit",
        "message": (
            "This turn already committed its 2 quick blocks. Another one is teaching, not "
            "punctuation: send it to compose_canvas as one brief."
        ),
        "detail": None,
        "retryable": False,
    }


async def test_cancellation_after_first_composer_batch_rejects_second_at_lock(
    db_session: AsyncSession,
) -> None:
    user_id = await seed_user(db_session)
    factory = session_factory(db_session)
    lifecycle = RunLifecycle(
        session_factory=factory,
        wake_channel=InMemoryStudyEventBus(),
        live_chat=LiveChatHub(),
    )
    created = await lifecycle.create_study(user_id=user_id, message="Teach me durable cancellation")

    async def tutor_stream(messages: list[ModelMessage], _: AgentInfo):
        if _tool_return_count(messages, "compose_canvas") == 0:
            yield {
                0: DeltaToolCall(
                    name="compose_canvas",
                    json_args=json.dumps({"brief": _compose_brief()}),
                    tool_call_id="cancel-compose",
                )
            }
            return
        yield "This text must not be reached after cancellation."

    async def composer_function(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        returns = _tool_return_count(messages, "apply_canvas_patch")
        if returns == 0:
            return _patch_call("cancel-patch-1", "The committed first batch")
        if returns == 1:
            await lifecycle.cancel_run(user_id=user_id, run_id=created.run_id)
            return _patch_call("cancel-patch-2", "The rejected second batch")
        return _completion_call(info)

    executor = PydanticRunExecutor(
        bindings=_bindings(
            tutor_stream=tutor_stream,
            composer_function=composer_function,
        )
    )
    await lifecycle.execute_run(created.run_id, RunControl(), executor)

    async with factory() as session:
        run = await session.get(Run, created.run_id)
        blocks = tuple(
            (await session.scalars(select(CanvasBlock).where(CanvasBlock.study_id == created.study_id))).all()
        )
        patch_events = tuple(
            (
                await session.scalars(
                    select(RunEvent).where(
                        RunEvent.run_id == created.run_id,
                        RunEvent.kind == "canvas.patch",
                    )
                )
            ).all()
        )
        assistant_messages = tuple(
            (
                await session.scalars(
                    select(StudyMessage).where(
                        StudyMessage.run_id == created.run_id,
                        StudyMessage.role == "assistant",
                    )
                )
            ).all()
        )

    assert run is not None and run.status == "cancelled"
    assert len(blocks) == 1
    assert len(patch_events) == 1
    assert assistant_messages == ()


async def test_projection_splices_completed_model_messages_as_one_whole_turn(
    db_session: AsyncSession,
) -> None:
    user_id = await seed_user(db_session)
    factory = session_factory(db_session)
    lifecycle = RunLifecycle(
        session_factory=factory,
        wake_channel=InMemoryStudyEventBus(),
        live_chat=LiveChatHub(),
    )
    created = await lifecycle.create_study(user_id=user_id, message="Teach me locks")
    await lifecycle.execute_run(created.run_id, RunControl(), FakeRunExecutor(delay_seconds=0))
    submitted = await lifecycle.send_message(
        user_id=user_id,
        study_id=created.study_id,
        command=SendMessageCommand(
            content="Now connect that to isolation levels",
            client_message_id=uuid4(),
        ),
    )

    async with factory() as session:
        first_run = await session.get(Run, created.run_id)
        projection = await build_study_projection(
            session,
            run_id=submitted.receipt.run_id,
            system_prompt=TUTOR_SYSTEM_PROMPT,
        )

    assert first_run is not None
    assert projection is not None
    expected_turn = ModelMessagesTypeAdapter.validate_python(first_run.model_messages)
    assert list(projection.message_history[1:-1]) == expected_turn
    current_context = projection.message_history[-1]
    assert isinstance(current_context, ModelRequest)
    assert any(
        isinstance(part, UserPromptPart)
        and isinstance(part.content, str)
        and part.content.startswith("<study_context>")
        for part in current_context.parts
    )
    assert projection.user_prompt == "Now connect that to isolation levels"


async def test_projection_keeps_cancelled_user_message_on_mid_run_redirect(
    db_session: AsyncSession,
) -> None:
    user_id = await seed_user(db_session)
    factory = session_factory(db_session)
    lifecycle = RunLifecycle(
        session_factory=factory,
        wake_channel=InMemoryStudyEventBus(),
        live_chat=LiveChatHub(),
    )
    created = await lifecycle.create_study(user_id=user_id, message="Teach me calculus")
    leaked = "PARTIAL_ASSISTANT_TRACE_MUST_NOT_LEAK"
    control = RunControl()
    executor = _SinkThenStopExecutor(leaked, error=CancellationRequestedError("cancelled"))
    execution = asyncio.create_task(lifecycle.execute_run(created.run_id, control, executor))
    await asyncio.wait_for(executor.started.wait(), timeout=2)
    submitted = await lifecycle.send_message(
        user_id=user_id,
        study_id=created.study_id,
        command=SendMessageCommand(content="Start with limits instead", client_message_id=uuid4()),
    )
    control.cancel_requested.set()
    executor.release.set()
    promoted = await execution

    assert submitted.cancel_run_id == created.run_id
    assert promoted.run_ids == (submitted.receipt.run_id,)

    async with factory() as session:
        dead = await session.get(Run, created.run_id)
        assistant = await session.scalar(
            select(StudyMessage).where(
                StudyMessage.run_id == created.run_id,
                StudyMessage.role == "assistant",
            )
        )
        projection = await build_study_projection(
            session,
            run_id=submitted.receipt.run_id,
            system_prompt=TUTOR_SYSTEM_PROMPT,
        )

    assert dead is not None and dead.status == "cancelled"
    assert assistant is None
    assert projection is not None
    history = ModelMessagesTypeAdapter.dump_json(list(projection.message_history)).decode()
    assert _learner_turns(projection) == ["Teach me calculus"]
    assert leaked not in history
    assert projection.user_prompt == "Start with limits instead"


async def test_projection_keeps_failed_user_message_without_assistant_trace(
    db_session: AsyncSession,
) -> None:
    user_id = await seed_user(db_session)
    factory = session_factory(db_session)
    lifecycle = RunLifecycle(
        session_factory=factory,
        wake_channel=InMemoryStudyEventBus(),
        live_chat=LiveChatHub(),
    )
    created = await lifecycle.create_study(user_id=user_id, message="Teach me calculus")
    leaked = "FAILED_ASSISTANT_TRACE_MUST_NOT_LEAK"
    executor = _SinkThenStopExecutor(leaked, error=RuntimeError("tutor exploded"))
    executor.release.set()
    await lifecycle.execute_run(created.run_id, RunControl(), executor)
    submitted = await lifecycle.send_message(
        user_id=user_id,
        study_id=created.study_id,
        command=SendMessageCommand(content="Try again from first principles", client_message_id=uuid4()),
    )

    async with factory() as session:
        dead = await session.get(Run, created.run_id)
        assistant = await session.scalar(
            select(StudyMessage).where(
                StudyMessage.run_id == created.run_id,
                StudyMessage.role == "assistant",
            )
        )
        projection = await build_study_projection(
            session,
            run_id=submitted.receipt.run_id,
            system_prompt=TUTOR_SYSTEM_PROMPT,
        )

    assert dead is not None and dead.status == "failed"
    assert assistant is None
    assert projection is not None
    history = ModelMessagesTypeAdapter.dump_json(list(projection.message_history)).decode()
    assert _learner_turns(projection) == ["Teach me calculus"]
    assert leaked not in history
    assert projection.user_prompt == "Try again from first principles"


async def test_fake_model_reload_mid_composition_restores_and_replays_exactly(
    db_session: AsyncSession,
) -> None:
    user_id = await seed_user(db_session)
    factory = session_factory(db_session)
    event_bus = InMemoryStudyEventBus()
    live_chat = LiveChatHub()
    lifecycle = RunLifecycle(
        session_factory=factory,
        wake_channel=event_bus,
        live_chat=live_chat,
    )
    created = await lifecycle.create_study(user_id=user_id, message="Teach me restore semantics")
    first_batch_landed = asyncio.Event()
    release_second_batch = asyncio.Event()

    async def tutor_stream(messages: list[ModelMessage], _: AgentInfo):
        if _tool_return_count(messages, "compose_canvas") == 0:
            yield {
                0: DeltaToolCall(
                    name="compose_canvas",
                    json_args=json.dumps({"brief": _compose_brief()}),
                    tool_call_id="reload-compose",
                )
            }
            return
        yield "The durable canvas is ready."

    async def composer_function(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        returns = _tool_return_count(messages, "apply_canvas_patch")
        if returns == 0:
            return _patch_call("reload-patch-1", "First durable batch")
        if returns == 1:
            first_batch_landed.set()
            await release_second_batch.wait()
            return _patch_call("reload-patch-2", "Second durable batch")
        return _completion_call(info)

    executor = PydanticRunExecutor(
        bindings=_bindings(
            tutor_stream=tutor_stream,
            composer_function=composer_function,
        )
    )
    execution = asyncio.create_task(lifecycle.execute_run(created.run_id, RunControl(), executor))
    try:
        await asyncio.wait_for(first_batch_landed.wait(), timeout=2)
        mid_restore = await get_study_restore(
            session_factory=factory,
            live_chat=live_chat,
            user_id=user_id,
            study_id=created.study_id,
        )
        streamer = StudyEventStreamer(
            session_factory=factory,
            event_bus=event_bus,
            live_chat=live_chat,
            heartbeat_seconds=0.01,
        )
        mid_replay = await streamer.replay(created.study_id, after=0)

        assert mid_restore.canvas_version == 1
        assert len(mid_restore.blocks) == 1
        assert mid_restore.active_run is not None
        mid_patch_events = [event for event in mid_replay.events if event.kind == "canvas.patch"]
        assert len(mid_patch_events) == 1
        assert _event_block_ids(mid_patch_events[0].payload) == (mid_restore.blocks[0].id,)
    finally:
        release_second_batch.set()
        await execution

    final_restore = await get_study_restore(
        session_factory=factory,
        live_chat=live_chat,
        user_id=user_id,
        study_id=created.study_id,
    )
    final_replay = await streamer.replay(created.study_id, after=0)
    replayed_block_ids = tuple(
        block_id
        for event in final_replay.events
        if event.kind == "canvas.patch"
        for block_id in _event_block_ids(event.payload)
    )
    assert final_restore.canvas_version == 2
    assert tuple(block.id for block in final_restore.blocks) == replayed_block_ids


def _bindings(
    *,
    tutor_stream: StreamFunctionDef,
    composer_function: FunctionDef | None = None,
) -> AgentModelBindings:
    configured_composer = composer_function
    if composer_function is None:

        def default_composer(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
            del messages
            return _completion_call(info)

        configured_composer = default_composer
    assert configured_composer is not None
    return AgentModelBindings(
        tutor=ModelBinding(
            model=FunctionModel(stream_function=tutor_stream, model_name="scripted-tutor"),
            settings={"thinking": False},
        ),
        composer=ModelBinding(
            model=FunctionModel(configured_composer, model_name="scripted-composer"),
            settings={"thinking": "low"},
        ),
        planner=ModelBinding(
            model=FunctionModel(_planner_stub, model_name="scripted-planner"),
            settings={"thinking": "xhigh"},
        ),
        illustrator=ModelBinding(
            model=FunctionModel(_illustrator_stub, model_name="scripted-illustrator"),
            settings={"thinking": "high"},
        ),
    )


def _illustrator_stub(_: list[ModelMessage], info: AgentInfo) -> ModelResponse:
    return ModelResponse(
        parts=[
            ToolCallPart(
                tool_name=info.output_tools[0].name,
                tool_call_id="scripted-illustration",
                args={
                    "schema_version": 1,
                    "svg": (
                        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10" role="img">'
                        "<title>t</title><desc>d</desc>"
                        '<rect class="ill-panel" x="0" y="0" width="10" height="10"/></svg>'
                    ),
                },
            )
        ]
    )


def _planner_stub(_: list[ModelMessage], info: AgentInfo) -> ModelResponse:
    return ModelResponse(
        parts=[
            ToolCallPart(
                tool_name=info.output_tools[0].name,
                tool_call_id="planner-completion",
                args={
                    "schema_version": 1,
                    "title": "Plan",
                    "overview": "A focused learning path.",
                    "items": [
                        {
                            "item_key": "foundation",
                            "title": "Foundation",
                            "objective": "Establish the prerequisite concept.",
                            "prerequisites": [],
                            "page_ranges": [],
                        }
                    ],
                },
            )
        ]
    )


def _compose_brief() -> dict[str, object]:
    return {
        "schema_version": 1,
        "objective": "Explain durable cancellation.",
        "depth": "standard",
        "audience": {
            "level": "intermediate",
            "language": "en",
        },
        "constraints": [],
        "style_contract": ["Prefer short paragraphs and explicit transitions."],
        "block_count": {"minimum": 3, "maximum": 3},
        "plan_item": None,
        "focus_blocks": [],
        "source_policy": "general_knowledge",
        "grounding": [],
    }


def _patch_call(tool_call_id: str, content: str) -> ModelResponse:
    return ModelResponse(
        parts=[
            ToolCallPart(
                tool_name="apply_canvas_patch",
                tool_call_id=tool_call_id,
                args={
                    "operations": [
                        {
                            "op": "append",
                            "blocks": [
                                {
                                    "type": "text",
                                    "content": content,
                                    "style": "default",
                                }
                            ],
                        }
                    ]
                },
            )
        ]
    )


def _completion_call(info: AgentInfo) -> ModelResponse:
    return ModelResponse(
        parts=[
            ToolCallPart(
                tool_name=info.output_tools[0].name,
                tool_call_id="composition-complete",
                args={
                    "schema_version": 1,
                    "claimed_status": "completed",
                    "claimed_block_ids": [],
                    "claimed_failures": [],
                    "addressed_objectives": ["Explain durable cancellation."],
                },
            )
        ]
    )


def _tool_return_count(messages: list[ModelMessage], tool_name: str) -> int:
    return len(_tool_returns(messages, tool_name))


def _tool_returns(messages: list[ModelMessage], tool_name: str) -> list[ToolReturnPart]:
    return [
        part
        for message in messages
        if isinstance(message, ModelRequest)
        for part in message.parts
        if isinstance(part, ToolReturnPart) and part.tool_name == tool_name
    ]


def _tool_return(messages: list[ModelMessage], tool_name: str) -> ToolReturnPart:
    returns = _tool_returns(messages, tool_name)
    assert len(returns) == 1
    return returns[0]


def _tool_call_count(messages: list[ModelMessage], tool_name: str) -> int:
    return sum(
        1
        for message in messages
        if isinstance(message, ModelResponse)
        for part in message.parts
        if isinstance(part, ToolCallPart) and part.tool_name == tool_name
    )


def _event_block_ids(payload: dict[str, object]) -> tuple[UUID, ...]:
    operations = payload["operations"]
    assert isinstance(operations, list)
    block_ids: list[UUID] = []
    for operation in operations:
        assert isinstance(operation, dict)
        blocks = operation.get("blocks")
        if blocks is None:
            blocks = [operation["block"]]
        assert isinstance(blocks, list)
        for block in blocks:
            assert isinstance(block, dict)
            block_ids.append(UUID(str(block["id"])))
    return tuple(block_ids)
