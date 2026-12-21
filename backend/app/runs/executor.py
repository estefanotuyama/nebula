import asyncio
import json
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Protocol, cast
from uuid import UUID, uuid4

from pydantic_ai import (
    AgentRunResultEvent,
    FunctionToolCallEvent,
    PartDeltaEvent,
    PartStartEvent,
    TextPart,
    TextPartDelta,
    ThinkingPart,
    ThinkingPartDelta,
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
from pydantic_ai.usage import RunUsage
from pydantic_core import to_json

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
from app.runs.events import RunPhase
from app.studies.projection import StudyProjection

TextSink = Callable[[str], Awaitable[object]]
ToolActivitySink = Callable[[str], Awaitable[object]]
RunPhaseSink = Callable[[RunPhase], Awaitable[object]]


@dataclass(frozen=True)
class RunExecutionContext:
    run_id: UUID
    study_id: UUID
    projection: StudyProjection


def _usage_payload(usage: RunUsage) -> dict[str, object]:
    # RunUsage is a third-party dataclass, so its field types are not ours to hold still. Its `cost`
    # field is a Decimal, which asdict() copies verbatim into a JSONB column that json.dumps cannot
    # encode, failing the run at _finish_run *after* the model already answered. Serializing through
    # pydantic keeps the payload JSON-native across whatever fields the library adds next.
    return cast(dict[str, object], json.loads(to_json(usage)))


@dataclass(frozen=True)
class RunExecutionResult:
    assistant_text: str
    model_messages: list[dict[str, object]]
    usage: dict[str, object]
    start_run_ids: tuple[UUID, ...] = ()
    launched_job_ids: tuple[UUID, ...] = ()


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
        tool_activity_sink: ToolActivitySink,
        phase_sink: RunPhaseSink,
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
        tool_activity_sink: ToolActivitySink,
        phase_sink: RunPhaseSink,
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
            planner_model=bindings.planner,
            canvas=CanvasRunState(expected_canvas_version=context.projection.snapshot.canvas_version),
            current_learner_request=context.projection.user_prompt,
            tool_availability=ToolAvailability(
                topic_id=context.projection.snapshot.topic_id,
                has_source=any(
                    source.status == "ready" for source in context.projection.snapshot.source_manifest
                ),
            ),
        )
        usage_limits = UsageLimits()
        text_parts: list[str] = []
        phase: RunPhase = "awaiting"
        result_event: AgentRunResultEvent[str] | None = None

        async def set_phase(next_phase: RunPhase) -> None:
            nonlocal phase
            if next_phase == phase:
                return
            phase = next_phase
            await phase_sink(next_phase)

        # Pydantic AI skips a None prompt when history ends in ModelResponse.
        # Interaction and settled-work turns have no StudyMessage; "" is not a learner sentence.
        async with tutor_agent.run_stream_events(
            "" if context.projection.user_prompt is None else context.projection.user_prompt,
            message_history=context.projection.message_history,
            conversation_id=str(context.study_id),
            deps=deps,
            model=bindings.tutor.model,
            model_settings=bindings.tutor.settings,
            usage_limits=usage_limits,
        ) as events:
            async for event in events:
                self._raise_if_cancelled(cancellation)
                if _is_thinking_event(event):
                    await set_phase("thinking")
                if isinstance(event, FunctionToolCallEvent) and event.part.tool_name != "inspect_canvas":
                    await tool_activity_sink(event.part.tool_name)
                    await set_phase("tool")
                fragment = _text_fragment(event)
                if fragment:
                    await set_phase("responding")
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
            usage=_usage_payload(result_event.result.usage),
            start_run_ids=tuple(deps.launched_run_ids),
            launched_job_ids=tuple(deps.launched_job_ids),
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
        super().__init__(bindings=fake_model_bindings(delay_seconds))


def _text_fragment(event: object) -> str | None:
    if isinstance(event, PartStartEvent) and isinstance(event.part, TextPart):
        return event.part.content
    if isinstance(event, PartDeltaEvent) and isinstance(event.delta, TextPartDelta):
        return event.delta.content_delta
    return None


def _is_thinking_event(event: object) -> bool:
    return (isinstance(event, PartStartEvent) and isinstance(event.part, ThinkingPart)) or (
        isinstance(event, PartDeltaEvent) and isinstance(event.delta, ThinkingPartDelta)
    )


def fake_model_bindings(delay_seconds: float) -> AgentModelBindings:
    async def tutor_stream(
        messages: list[ModelMessage],
        _: AgentInfo,
    ):
        prompt = (_current_user_prompt(messages) or "").casefold()
        if not prompt and _snapshot_reports_settled_work(messages):
            for fragment in ("The drawing is in place. ", "Start at the ball and follow it down."):
                if delay_seconds:
                    await asyncio.sleep(delay_seconds)
                yield fragment
            return
        if "remember preference" in prompt:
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
        if "master" in prompt:
            if _tool_return_count(messages, "draft_plan") == 0:
                yield {
                    0: DeltaToolCall(
                        name="draft_plan",
                        json_args=json.dumps(
                            {
                                "request": {
                                    "goal": _current_user_prompt(messages) or "Master the topic",
                                    "constraints": [],
                                    "source_ids": [],
                                }
                            }
                        ),
                        tool_call_id="fake-draft-plan",
                    )
                }
                return
            yield "I drafted a learning path for your review."
            return
        if "accept" in prompt or "approve" in prompt:
            if _tool_return_count(messages, "adopt_plan") == 0:
                draft = _latest_tool_result(messages, "draft_plan")
                if draft is not None:
                    yield {
                        0: DeltaToolCall(
                            name="adopt_plan",
                            json_args=json.dumps(
                                {
                                    "request": {
                                        "plan_id": draft["plan_id"],
                                        "expected_version": draft["version"],
                                    }
                                }
                            ),
                            tool_call_id="fake-adopt-plan",
                        )
                    }
                    return
            yield "Your plan is now a Topic."
            return
        if "start" in prompt and "lesson" in prompt:
            if _tool_return_count(messages, "start_lesson") == 0:
                yield {
                    0: DeltaToolCall(
                        name="start_lesson",
                        json_args=json.dumps({"request": {"plan_item_id": None}}),
                        tool_call_id="fake-start-lesson",
                    )
                }
                return
            yield "Your first lesson is ready."
            return
        if _tool_return_count(messages, "compose_canvas") == 0:
            objective = "Build a clear mental model from foundations to application."
            if "illustrate" in prompt:
                objective = "Illustrate the core intuition for the learner."
                if "broken" in prompt or "degrade" in prompt:
                    objective = "Illustrate force_degrade: the intuition drawing must fail sanitization."
            grounded = _snapshot_has_ready_source(messages)
            if grounded:
                objective = "Teach the uploaded deck, grounding claims in its pages."
            brief = {
                "schema_version": 1,
                "objective": objective,
                "depth": "standard",
                "audience": {
                    "level": "beginner",
                    "language": "en",
                },
                "constraints": [],
                "style_contract": ["Prefer short paragraphs and explicit transitions."],
                "block_count": {"minimum": 3, "maximum": 6},
                "plan_item": None,
                "focus_blocks": [],
                "source_policy": "grounded" if grounded else "general_knowledge",
                "grounding": [],
            }
            yield {
                0: DeltaToolCall(
                    name="compose_canvas",
                    json_args=json.dumps({"brief": brief}),
                    tool_call_id="fake-compose",
                )
            }
            return
        for fragment in ("Let's build ", "a clear mental model ", "from the foundations up."):
            if delay_seconds:
                await asyncio.sleep(delay_seconds)
            yield fragment

    def composer_function(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        brief_text = _current_user_prompt(messages) or ""
        brief = brief_text.casefold()
        grounding = _brief_grounding(brief_text)
        if grounding:
            if _tool_return_count(messages, "apply_canvas_patch") == 0:
                first_ref = grounding[0]["source_ref"]
                return ModelResponse(
                    parts=[
                        ToolCallPart(
                            tool_name="apply_canvas_patch",
                            tool_call_id="fake-grounded-patch",
                            args={
                                "operations": [
                                    {
                                        "op": "append",
                                        "blocks": [
                                            {"type": "heading", "level": 1, "text": "From your deck"},
                                            {
                                                "type": "text",
                                                "content": "Grounded directly in the uploaded pages.",
                                                "style": "default",
                                                "source_refs": [first_ref],
                                            },
                                            {
                                                "type": "callout",
                                                "variant": "tip",
                                                "title": "Beyond the deck",
                                                "content": "Supplemental context; it carries no source refs.",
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
                            "claimed_status": "completed",
                            "claimed_block_ids": [],
                            "claimed_failures": [],
                            "addressed_objectives": ["Teach the uploaded deck from its pages."],
                        },
                    )
                ]
            )
        if "illustrate" in brief:
            if _tool_return_count(messages, "queue_illustration") == 0:
                intuition = (
                    "force_degrade metaphor" if "force_degrade" in brief else "A ball rolling downhill."
                )
                return ModelResponse(
                    parts=[
                        ToolCallPart(
                            tool_name="queue_illustration",
                            tool_call_id="fake-queue-illustration",
                            args={
                                "request": {
                                    "schema_version": 1,
                                    "title": "The core intuition",
                                    "alt_text": "An intuition diagram of the core idea.",
                                    "description": "A visual metaphor for the mechanism.",
                                    "intuition": intuition,
                                    "audience": {"level": "beginner", "language": "en"},
                                    "constraints": [],
                                },
                                "fallback": {
                                    "type": "text",
                                    "content": "The mechanism settles like a ball into its lowest point.",
                                    "style": "default",
                                },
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
                            "claimed_status": "completed",
                            "claimed_block_ids": [],
                            "claimed_failures": [],
                            "addressed_objectives": ["Convey the core intuition visually."],
                        },
                    )
                ]
            )
        patch_returns = _tool_return_count(messages, "apply_canvas_patch")
        plan_item = _brief_plan_item(brief_text)
        heading = str(plan_item["title"]) if plan_item is not None else "A clear starting point"
        lead = (
            str(plan_item["objective"])
            if plan_item is not None
            else "Start with the central idea, then attach each detail to it."
        )
        definition = (
            str(plan_item["objective"])
            if plan_item is not None
            else "A mental model is useful when it predicts what happens next."
        )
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
                                        {"type": "heading", "level": 1, "text": heading},
                                        {
                                            "type": "text",
                                            "content": lead,
                                            "style": "lead",
                                        },
                                        {
                                            "type": "callout",
                                            "variant": "definition",
                                            "title": "Core idea",
                                            "content": definition,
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
                            }
                        ],
                        "addressed_objectives": ["Build a clear mental model."],
                    },
                )
            ]
        )

    def planner_function(_: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        output_tool = info.output_tools[0].name
        return ModelResponse(
            parts=[
                ToolCallPart(
                    tool_name=output_tool,
                    tool_call_id="fake-plan",
                    args={
                        "schema_version": 1,
                        "title": "A durable learning path",
                        "overview": "Build foundations before applying them in a fresh lesson.",
                        "items": [
                            {
                                "item_key": "foundations",
                                "title": "Foundations",
                                "objective": "Establish the concepts needed for later practice.",
                                "prerequisites": [],
                                "page_ranges": [],
                            },
                            {
                                "item_key": "application",
                                "title": "Application",
                                "objective": "Apply the foundation to a representative problem.",
                                "prerequisites": ["foundations"],
                                "page_ranges": [],
                            },
                        ],
                    },
                )
            ]
        )

    def illustrator_function(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        request = " ".join(
            part.content
            for message in messages
            if isinstance(message, ModelRequest)
            for part in message.parts
            if isinstance(part, UserPromptPart) and isinstance(part.content, str)
        ).casefold()
        svg = _FAKE_INVALID_SVG if "force_degrade" in request else _FAKE_VALID_SVG
        output_tool = info.output_tools[0].name
        return ModelResponse(
            parts=[
                ToolCallPart(
                    tool_name=output_tool,
                    tool_call_id="fake-illustration",
                    args={"schema_version": 1, "svg": svg},
                )
            ]
        )

    tutor_model = FunctionModel(stream_function=tutor_stream, model_name="fake-tutor")
    composer_model = FunctionModel(composer_function, model_name="fake-composer")
    planner_model = FunctionModel(planner_function, model_name="fake-planner")
    illustrator_model = FunctionModel(illustrator_function, model_name="fake-illustrator")
    return AgentModelBindings(
        tutor=ModelBinding(model=tutor_model, settings={"thinking": False}),
        composer=ModelBinding(model=composer_model, settings={"thinking": "low"}),
        planner=ModelBinding(model=planner_model, settings={"thinking": "xhigh"}),
        illustrator=ModelBinding(model=illustrator_model, settings={"thinking": "high"}),
    )


_FAKE_VALID_SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 220 120" role="img">'
    "<title>The core intuition</title><desc>A ball settling into the lowest point of a curve.</desc>"
    '<path class="ill-stroke" fill="none" d="M10 20 Q110 140 210 20"/>'
    '<circle class="ill-fill-a ill-stroke-a" cx="110" cy="86" r="10"/>'
    '<text class="ill-text" x="70" y="112">Lowest point</text></svg>'
)

# Rejected on every attempt (color literal is not a theme class), so retries exhaust into a degrade.
_FAKE_INVALID_SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100" role="img">'
    "<title>t</title><desc>d</desc>"
    '<rect fill="#ff0000" x="0" y="0" width="50" height="50"/></svg>'
)


def _snapshot_has_ready_source(messages: list[ModelMessage]) -> bool:
    for message in messages:
        if not isinstance(message, ModelRequest):
            continue
        for part in message.parts:
            if (
                isinstance(part, UserPromptPart)
                and isinstance(part.content, str)
                and part.content.startswith("<study_context>")
                and "source_manifest" in part.content
                and '"status":"ready"' in part.content
            ):
                return True
    return False


def _snapshot_reports_settled_work(messages: list[ModelMessage]) -> bool:
    return any(
        isinstance(part, UserPromptPart)
        and isinstance(part.content, str)
        and part.content.startswith("<study_context>")
        and '"settled_work":[{' in part.content
        for message in messages
        if isinstance(message, ModelRequest)
        for part in message.parts
    )


def _brief_payload(brief_text: str) -> dict[str, object]:
    try:
        brief = json.loads(brief_text.split("\n<learner_memory>", maxsplit=1)[0])
    except (json.JSONDecodeError, TypeError):
        return {}
    return brief if isinstance(brief, dict) else {}


def _brief_grounding(brief_text: str) -> list[dict[str, object]]:
    grounding = _brief_payload(brief_text).get("grounding")
    return grounding if isinstance(grounding, list) else []


def _brief_plan_item(brief_text: str) -> dict[str, object] | None:
    plan_item = _brief_payload(brief_text).get("plan_item")
    if not isinstance(plan_item, dict):
        return None
    title = plan_item.get("title")
    objective = plan_item.get("objective")
    if isinstance(title, str) and title and isinstance(objective, str) and objective:
        return plan_item
    return None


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


def _latest_tool_result(messages: list[ModelMessage], tool_name: str) -> dict[str, object] | None:
    for message in reversed(messages):
        if not isinstance(message, ModelRequest):
            continue
        for part in reversed(message.parts):
            if not isinstance(part, ToolReturnPart) or part.tool_name != tool_name:
                continue
            if isinstance(part.content, str):
                try:
                    payload = json.loads(part.content)
                except json.JSONDecodeError:
                    return None
            elif isinstance(part.content, dict):
                payload = part.content
            else:
                return None
            return cast(dict[str, object], payload) if isinstance(payload, dict) else None
    return None
