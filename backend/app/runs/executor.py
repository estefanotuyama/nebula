import asyncio
import json
from collections.abc import Awaitable, Callable
from dataclasses import asdict, dataclass
from typing import Protocol, cast
from uuid import UUID, uuid4

import logfire
from pydantic_ai import (
    AgentRunResultEvent,
    PartDeltaEvent,
    PartStartEvent,
    TextPart,
    TextPartDelta,
    UsageLimits,
)
from pydantic_ai.messages import (
    ModelMessage,
    ModelRequest,
    ModelResponse,
    ToolCallPart,
    ToolReturnPart,
    UserPromptPart,
)
from pydantic_ai.models.function import AgentInfo, DeltaToolCall, FunctionModel

from app.agents.deps import (
    AgentServices,
    AppDeps,
    CancellationToken,
    CanvasRunState,
    ToolAvailability,
)
from app.agents.models import AgentModelBindings, ModelBinding, build_agent_model_bindings
from app.agents.tutor.agent import tutor_agent
from app.core.config import Settings
from app.core.exceptions import CancellationRequestedError
from app.core.wake_channel import StudyWakeChannel
from app.studies.projection import StudyProjection

TextSink = Callable[[str], Awaitable[object]]


@dataclass(frozen=True)
class RunExecutionContext:
    run_id: UUID
    study_id: UUID
    projection: StudyProjection


@dataclass(frozen=True)
class RunExecutionResult:
    assistant_text: str
    model_messages: list[dict[str, object]]
    usage: dict[str, object]


class RunShutdownRequestedError(Exception):
    pass


class RunExecutor(Protocol):
    async def execute(
        self,
        context: RunExecutionContext,
        *,
        services: AgentServices,
        event_emitter: StudyWakeChannel,
        cancellation: CancellationToken,
        text_sink: TextSink,
    ) -> RunExecutionResult: ...


class PydanticRunExecutor:
    def __init__(
        self,
        *,
        settings: Settings | None = None,
        bindings: AgentModelBindings | None = None,
    ) -> None:
        if settings is None and bindings is None:
            raise ValueError("settings or model bindings are required")
        self._settings = settings
        self._bindings = bindings

    async def execute(
        self,
        context: RunExecutionContext,
        *,
        services: AgentServices,
        event_emitter: StudyWakeChannel,
        cancellation: CancellationToken,
        text_sink: TextSink,
    ) -> RunExecutionResult:
        self._raise_if_cancelled(cancellation)
        bindings = self._model_bindings()
        deps = AppDeps(
            study=context.projection.snapshot,
            services=services,
            run_id=context.run_id,
            cancellation=cancellation,
            event_emitter=event_emitter,
            composer_model=bindings.composer,
            canvas=CanvasRunState(expected_canvas_version=context.projection.snapshot.canvas_version),
            tool_availability=ToolAvailability(
                has_topic=context.projection.snapshot.topic_id is not None,
                has_source=any(
                    source.status == "ready" for source in context.projection.snapshot.source_manifest
                ),
            ),
        )
        usage_limits = UsageLimits()
        text_parts: list[str] = []
        result_event: AgentRunResultEvent[str] | None = None
        with logfire.span(
            "execute tutor run",
            study_id=str(context.study_id),
            run_id=str(context.run_id),
            role="tutor",
        ):
            async with tutor_agent.run_stream_events(
                context.projection.user_prompt,
                message_history=context.projection.message_history,
                deps=deps,
                model=bindings.tutor.model,
                model_settings=bindings.tutor.settings,
                usage_limits=usage_limits,
                metadata={
                    "study_id": str(context.study_id),
                    "run_id": str(context.run_id),
                    "role": "tutor",
                },
            ) as events:
                async for event in events:
                    self._raise_if_cancelled(cancellation)
                    fragment = _text_fragment(event)
                    if fragment:
                        text_parts.append(fragment)
                        await text_sink(fragment)
                    if isinstance(event, AgentRunResultEvent):
                        result_event = event
        if result_event is None:
            raise RuntimeError("Tutor event stream ended without an AgentRunResultEvent")
        model_messages = cast(
            list[dict[str, object]],
            json.loads(result_event.result.new_messages_json()),
        )
        return RunExecutionResult(
            assistant_text="".join(text_parts),
            model_messages=model_messages,
            usage=cast(dict[str, object], asdict(result_event.result.usage)),
        )

    def _model_bindings(self) -> AgentModelBindings:
        if self._bindings is None:
            assert self._settings is not None
            self._bindings = build_agent_model_bindings(self._settings)
        return self._bindings

    @staticmethod
    def _raise_if_cancelled(cancellation: CancellationToken) -> None:
        if cancellation.shutdown_requested.is_set():
            raise RunShutdownRequestedError
        if cancellation.cancel_requested.is_set():
            raise CancellationRequestedError("run cancellation was requested")


class FakeRunExecutor(PydanticRunExecutor):
    def __init__(self, *, delay_seconds: float = 0.02) -> None:
        super().__init__(bindings=_fake_model_bindings(delay_seconds))


def _text_fragment(event: object) -> str | None:
    if isinstance(event, PartStartEvent) and isinstance(event.part, TextPart):
        return event.part.content
    if isinstance(event, PartDeltaEvent) and isinstance(event.delta, TextPartDelta):
        return event.delta.content_delta
    return None


def _fake_model_bindings(delay_seconds: float) -> AgentModelBindings:
    async def tutor_stream(
        messages: list[ModelMessage],
        _: AgentInfo,
    ):
        if "remember preference" in (_current_user_prompt(messages) or "").casefold():
            if _tool_return_count(messages, "remember_note") == 0:
                yield {
                    0: DeltaToolCall(
                        name="remember_note",
                        json_args=json.dumps(
                            {
                                "note": {
                                    "scope": "user",
                                    "kind": "preference",
                                    "concept_key": "explanation_style",
                                    "observation": "Prefer concrete examples before notation.",
                                    "basis": "stated",
                                }
                            }
                        ),
                        tool_call_id="fake-remember-note",
                    )
                }
                return
            yield "I will use a concrete example before notation."
            return
        if _tool_return_count(messages, "compose_canvas") == 0:
            brief = {
                "schema_version": 1,
                "objective": "Build a clear mental model from foundations to application.",
                "depth": "standard",
                "audience": {
                    "level": "beginner",
                    "language": "en",
                    "relevant_memory": [],
                },
                "constraints": [],
                "style_contract": ["Prefer short paragraphs and explicit transitions."],
                "block_count": {"minimum": 6, "maximum": 6},
                "plan_item": None,
                "focus_blocks": [],
                "source_policy": "general_knowledge",
                "grounding": [],
            }
            yield {
                0: DeltaToolCall(
                    name="compose_canvas",
                    json_args=json.dumps({"brief": brief, "placement": "append"}),
                    tool_call_id="fake-compose",
                )
            }
            return
        for fragment in ("Let's build ", "a clear mental model ", "from the foundations up."):
            if delay_seconds:
                await asyncio.sleep(delay_seconds)
            yield fragment

    def composer_function(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        patch_returns = _tool_return_count(messages, "apply_canvas_patch")
        if patch_returns == 0:
            return ModelResponse(
                parts=[
                    ToolCallPart(
                        tool_name="apply_canvas_patch",
                        tool_call_id="fake-patch-1",
                        args={
                            "operations": [
                                {
                                    "op": "append",
                                    "blocks": [
                                        {"type": "heading", "level": 1, "text": "A clear starting point"},
                                        {
                                            "type": "text",
                                            "content": (
                                                "Start with the central idea, then attach each detail to it."
                                            ),
                                            "style": "lead",
                                        },
                                        {
                                            "type": "callout",
                                            "variant": "definition",
                                            "title": "Core idea",
                                            "content": (
                                                "A mental model is useful when it predicts what happens next."
                                            ),
                                        },
                                    ],
                                }
                            ]
                        },
                    )
                ]
            )
        if patch_returns == 1:
            return ModelResponse(
                parts=[
                    ToolCallPart(
                        tool_name="apply_canvas_patch",
                        tool_call_id="fake-patch-2",
                        args={
                            "operations": [
                                {
                                    "op": "append",
                                    "blocks": [
                                        {"type": "heading", "level": 2, "text": "Make it concrete"},
                                        {
                                            "type": "code",
                                            "language": "text",
                                            "code": "observe -> predict -> check",
                                            "title": "A reusable loop",
                                            "explanation": (
                                                "Use the result of each check to refine the model."
                                            ),
                                        },
                                        {
                                            "type": "key_points",
                                            "title": "Keep in view",
                                            "items": [
                                                {"text": "Name the central idea.", "icon": None},
                                                {"text": "Connect each detail to it.", "icon": None},
                                            ],
                                        },
                                    ],
                                }
                            ]
                        },
                    )
                ]
            )
        output_tool = info.output_tools[0].name
        return ModelResponse(
            parts=[
                ToolCallPart(
                    tool_name=output_tool,
                    tool_call_id="fake-completion",
                    args={
                        "schema_version": 1,
                        "claimed_status": "failed",
                        "claimed_block_ids": [str(uuid4())],
                        "claimed_failures": [
                            {
                                "code": "invented_claim",
                                "message": "This model claim must not become application truth.",
                                "detail": None,
                            }
                        ],
                        "addressed_objectives": ["Build a clear mental model."],
                    },
                )
            ]
        )

    tutor_model = FunctionModel(stream_function=tutor_stream, model_name="fake-tutor")
    composer_model = FunctionModel(composer_function, model_name="fake-composer")
    return AgentModelBindings(
        tutor=ModelBinding(model=tutor_model, settings={"thinking": False}),
        composer=ModelBinding(model=composer_model, settings={"thinking": "low"}),
    )


def _tool_return_count(messages: list[ModelMessage], tool_name: str) -> int:
    current_turn = _current_turn_messages(messages)
    return sum(
        1
        for message in current_turn
        if isinstance(message, ModelRequest)
        for part in message.parts
        if isinstance(part, ToolReturnPart) and part.tool_name == tool_name
    )


def _current_turn_messages(messages: list[ModelMessage]) -> list[ModelMessage]:
    start = 0
    for index, message in enumerate(messages):
        if isinstance(message, ModelRequest) and any(
            isinstance(part, UserPromptPart) for part in message.parts
        ):
            start = index
    return messages[start:]


def _current_user_prompt(messages: list[ModelMessage]) -> str | None:
    for message in reversed(messages):
        if not isinstance(message, ModelRequest):
            continue
        for part in reversed(message.parts):
            if isinstance(part, UserPromptPart):
                return part.content if isinstance(part.content, str) else None
    return None
