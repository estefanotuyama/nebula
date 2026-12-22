import json
from types import SimpleNamespace
from typing import Any, cast
from uuid import uuid4

import pytest
from httpx2 import AsyncClient, MockTransport, Request, Response
from pydantic_ai.messages import (
    ModelMessage,
    ModelRequest,
    PartDeltaEvent,
    TextPart,
    ToolCallPart,
    ToolCallPartDelta,
    ToolReturnPart,
    UserPromptPart,
)
from pydantic_ai.models import ModelRequestParameters, override_allow_model_requests
from pydantic_ai.models.fallback import FallbackModel
from pydantic_ai.models.function import AgentInfo, FunctionModel
from pydantic_ai.providers.google import GoogleProvider
from pydantic_ai.providers.openai import OpenAIProvider
from pydantic_settings import SettingsConfigDict
from pytest import MonkeyPatch

from app.agents import models as model_bindings
from app.agents.composer.agent import composer_agent
from app.agents.deps import AppDeps, CanvasDigestItem, CanvasRunState, ToolAvailability
from app.agents.models import ModelBinding, build_agent_model_bindings, build_compactor_binding
from app.agents.tutor.agent import tutor_agent
from app.core.config import Settings


class NoEnvSettings(Settings):
    model_config = SettingsConfigDict(env_file=None)


def _openai_response(*, model: str = "gpt-6-luna") -> Response:
    return Response(
        200,
        json={
            "id": "resp_offline",
            "object": "response",
            "created_at": 0,
            "status": "completed",
            "model": model,
            "output": [
                {
                    "id": "msg_offline",
                    "type": "message",
                    "status": "completed",
                    "role": "assistant",
                    "content": [{"type": "output_text", "text": "offline", "annotations": []}],
                }
            ],
            "usage": {"input_tokens": 3, "output_tokens": 2, "total_tokens": 5},
        },
    )


def _google_response() -> Response:
    return Response(
        200,
        json={
            "candidates": [
                {"content": {"parts": [{"text": "offline"}], "role": "model"}, "finishReason": "STOP"}
            ],
            "usageMetadata": {"promptTokenCount": 3, "candidatesTokenCount": 2, "totalTokenCount": 5},
        },
    )


def _binding(settings: Settings, role: str) -> ModelBinding:
    if role == "compactor":
        return build_compactor_binding(settings)
    return getattr(build_agent_model_bindings(settings), role)


@pytest.mark.parametrize(
    ("role", "effort", "fallback_id"),
    [
        ("tutor", "high", "gemini-3.8-flash"),
        ("composer", "medium", "gemini-3.8-flash"),
        ("planner", "high", "gemini-3.8-flash"),
        ("illustrator", "high", "gemini-3.8-flash"),
        ("compactor", "none", "gemini-3.5-flash-lite"),
    ],
)
async def test_role_models_serialize_ids_and_unified_thinking(
    monkeypatch: MonkeyPatch, role: str, effort: str, fallback_id: str
) -> None:
    openai_requests: list[dict[str, Any]] = []
    google_requests: list[dict[str, Any]] = []
    google_urls: list[str] = []

    def respond_openai(request: Request) -> Response:
        openai_requests.append(json.loads(request.content))
        return _openai_response()

    def respond_google(request: Request) -> Response:
        google_requests.append(json.loads(request.content))
        google_urls.append(str(request.url))
        return _google_response()

    async with (
        AsyncClient(transport=MockTransport(respond_openai)) as openai_client,
        AsyncClient(transport=MockTransport(respond_google)) as google_client,
    ):
        openai_provider = OpenAIProvider(
            api_key="test", base_url="https://mock.invalid/v1", http_client=openai_client
        )
        google_provider = GoogleProvider(
            api_key="test", base_url="https://mock.invalid", http_client=google_client
        )
        monkeypatch.setattr(model_bindings, "OpenAIProvider", lambda **_: openai_provider)
        monkeypatch.setattr(model_bindings, "GoogleProvider", lambda **_: google_provider)
        settings = NoEnvSettings(openai_api_key="test", google_api_key="test")
        binding = _binding(settings, role)
        assert isinstance(binding.model, FallbackModel)
        request: list[ModelMessage] = [ModelRequest(parts=[UserPromptPart(content="offline")])]
        with override_allow_model_requests(True):
            primary = await binding.model.models[0].request(
                request, binding.settings, ModelRequestParameters()
            )
            fallback = await binding.model.models[1].request(
                request, binding.settings, ModelRequestParameters()
            )

    assert primary.model_name == "gpt-6-luna"
    assert fallback.model_name == fallback_id
    assert openai_requests[0]["model"] == "gpt-6-luna"
    assert openai_requests[0]["reasoning"] == {"effort": effort, "context": "all_turns"}
    assert fallback_id in google_urls[0]
    assert google_requests[0]["generationConfig"]["thinkingConfig"]["thinking_level"] == (
        "MINIMAL" if effort == "none" else effort.upper()
    )


async def test_composer_patch_bounds_reach_primary_and_fallback_tool_requests(
    monkeypatch: MonkeyPatch,
) -> None:
    class StopCapture(Exception):
        pass

    captured: list[AgentInfo] = []

    def capture(_messages: Any, info: AgentInfo) -> Any:
        captured.append(info)
        raise StopCapture

    with pytest.raises(StopCapture):
        await composer_agent.run(
            "probe", deps=cast(AppDeps, cast(Any, AppDeps).__new__(AppDeps)), model=FunctionModel(capture)
        )
    patch_tool = next(tool for tool in captured[0].function_tools if tool.name == "apply_canvas_patch")

    openai_requests: list[dict[str, Any]] = []
    google_requests: list[dict[str, Any]] = []

    def respond_openai(request: Request) -> Response:
        openai_requests.append(json.loads(request.content))
        return _openai_response()

    def respond_google(request: Request) -> Response:
        google_requests.append(json.loads(request.content))
        return _google_response()

    async with (
        AsyncClient(transport=MockTransport(respond_openai)) as openai_client,
        AsyncClient(transport=MockTransport(respond_google)) as google_client,
    ):
        monkeypatch.setattr(
            model_bindings,
            "OpenAIProvider",
            lambda **_: OpenAIProvider(
                api_key="test", base_url="https://mock.invalid/v1", http_client=openai_client
            ),
        )
        monkeypatch.setattr(
            model_bindings,
            "GoogleProvider",
            lambda **_: GoogleProvider(
                api_key="test", base_url="https://mock.invalid", http_client=google_client
            ),
        )
        settings = NoEnvSettings(openai_api_key="test", google_api_key="test")
        binding = build_agent_model_bindings(settings).composer
        assert isinstance(binding.model, FallbackModel)
        request: list[ModelMessage] = [ModelRequest(parts=[UserPromptPart(content="offline")])]
        params = ModelRequestParameters(function_tools=[patch_tool])
        with override_allow_model_requests(True):
            await binding.model.models[0].request(request, binding.settings, params)
            await binding.model.models[1].request(request, binding.settings, params)

    openai_tool = next(tool for tool in openai_requests[0]["tools"] if tool["name"] == "apply_canvas_patch")
    assert openai_tool["strict"] is True
    google_tool = google_requests[0]["tools"][0]["functionDeclarations"][0]
    assert google_tool["name"] == "apply_canvas_patch"
    for schema in (openai_tool["parameters"], google_tool["parameters_json_schema"]):
        operations = schema["properties"]["operations"]
        blocks = schema["$defs"]["ComposerAppendOperation"]["properties"]["blocks"]
        assert (operations["minItems"], operations["maxItems"]) == (1, 3)
        assert (blocks["minItems"], blocks["maxItems"]) == (1, 3)


async def test_exact_canvas_choices_reach_strict_primary_and_fallback_tool_requests(
    monkeypatch: MonkeyPatch,
) -> None:
    class StopCapture(Exception):
        pass

    ids = (uuid4(), uuid4(), uuid4())
    deps = cast(AppDeps, cast(Any, AppDeps).__new__(AppDeps))
    object.__setattr__(deps, "tool_availability", ToolAvailability(topic_id=None, has_source=False))
    object.__setattr__(deps, "canvas", CanvasRunState(expected_canvas_version=3))
    object.__setattr__(
        deps,
        "study",
        SimpleNamespace(
            canvas_digest=tuple(
                CanvasDigestItem(
                    id=block_id,
                    position=position,
                    type="text",
                    revision=1,
                    status="active",
                    section=None,
                    semantic_label=f"Block {position}",
                )
                for position, block_id in enumerate(ids)
            ),
            canvas_version=3,
            pinned_block=None,
        ),
    )
    captured: list[AgentInfo] = []

    def capture(_messages: Any, info: AgentInfo) -> Any:
        captured.append(info)
        raise StopCapture

    with pytest.raises(StopCapture):
        await tutor_agent.run("probe", deps=deps, model=FunctionModel(capture))
    canvas_tools = [
        tool for tool in captured[0].function_tools if tool.name in {"inspect_canvas", "revise_canvas"}
    ]
    openai_requests: list[dict[str, Any]] = []
    google_requests: list[dict[str, Any]] = []

    def respond_openai(request: Request) -> Response:
        openai_requests.append(json.loads(request.content))
        return _openai_response()

    def respond_google(request: Request) -> Response:
        google_requests.append(json.loads(request.content))
        return _google_response()

    async with (
        AsyncClient(transport=MockTransport(respond_openai)) as openai_client,
        AsyncClient(transport=MockTransport(respond_google)) as google_client,
    ):
        monkeypatch.setattr(
            model_bindings,
            "OpenAIProvider",
            lambda **_: OpenAIProvider(
                api_key="test", base_url="https://mock.invalid/v1", http_client=openai_client
            ),
        )
        monkeypatch.setattr(
            model_bindings,
            "GoogleProvider",
            lambda **_: GoogleProvider(
                api_key="test", base_url="https://mock.invalid", http_client=google_client
            ),
        )
        settings = NoEnvSettings(openai_api_key="test", google_api_key="test")
        binding = build_agent_model_bindings(settings).tutor
        assert isinstance(binding.model, FallbackModel)
        request: list[ModelMessage] = [ModelRequest(parts=[UserPromptPart(content="offline")])]
        params = ModelRequestParameters(function_tools=canvas_tools)
        with override_allow_model_requests(True):
            await binding.model.models[0].request(request, binding.settings, params)
            await binding.model.models[1].request(request, binding.settings, params)

    expected = {str(block_id) for block_id in ids}
    for tool in openai_requests[0]["tools"]:
        assert tool["strict"] is True
        assert set(tool["parameters"]["properties"]["block_ids"]["items"]["enum"]) == expected
    for tool in google_requests[0]["tools"][0]["functionDeclarations"]:
        assert set(tool["parameters_json_schema"]["properties"]["block_ids"]["items"]["enum"]) == expected


async def test_luna_replays_reasoning_phase_and_tool_history(monkeypatch: MonkeyPatch) -> None:
    requests: list[dict[str, Any]] = []

    def respond(request: Request) -> Response:
        requests.append(json.loads(request.content))
        if len(requests) == 1:
            response = _openai_response().json()
            response["output"] = [
                {
                    "id": "rs_offline",
                    "type": "reasoning",
                    "summary": [{"type": "summary_text", "text": "summary"}],
                    "encrypted_content": "encrypted-offline",
                },
                {
                    "id": "msg_offline",
                    "type": "message",
                    "status": "completed",
                    "role": "assistant",
                    "phase": "commentary",
                    "content": [{"type": "output_text", "text": "Checking", "annotations": []}],
                },
                {
                    "id": "fc_offline",
                    "type": "function_call",
                    "status": "completed",
                    "call_id": "call_offline",
                    "name": "lookup",
                    "arguments": "{}",
                },
            ]
            return Response(200, json=response)
        return _openai_response()

    async with AsyncClient(transport=MockTransport(respond)) as client:
        provider = OpenAIProvider(api_key="test", base_url="https://mock.invalid/v1", http_client=client)
        monkeypatch.setattr(model_bindings, "OpenAIProvider", lambda **_: provider)
        settings = NoEnvSettings(openai_api_key="test", google_api_key="test")
        binding = build_agent_model_bindings(settings).tutor
        first_request = ModelRequest(parts=[UserPromptPart(content="offline")])
        with override_allow_model_requests(True):
            first = await binding.model.request([first_request], binding.settings, ModelRequestParameters())
            await binding.model.request(
                [
                    first_request,
                    first,
                    ModelRequest(parts=[ToolReturnPart("lookup", "found", "call_offline")]),
                ],
                binding.settings,
                ModelRequestParameters(),
            )

    assert requests[0]["include"] == ["reasoning.encrypted_content"]
    second_input = requests[1]["input"]
    assert any(
        item.get("type") == "reasoning" and item.get("encrypted_content") == "encrypted-offline"
        for item in second_input
    )
    assert any(item.get("type") == "message" and item.get("phase") == "commentary" for item in second_input)
    assert any(
        item.get("type") == "function_call" and item.get("call_id") == "call_offline" for item in second_input
    )
    assert any(
        item.get("type") == "function_call_output" and item.get("call_id") == "call_offline"
        for item in second_input
    )


async def test_fallback_uses_google_after_primary_api_error(monkeypatch: MonkeyPatch) -> None:
    openai_calls = 0
    google_calls = 0

    def fail_openai(_request: Request) -> Response:
        nonlocal openai_calls
        openai_calls += 1
        return Response(503, json={"error": {"message": "offline", "type": "server_error"}})

    def respond_google(_request: Request) -> Response:
        nonlocal google_calls
        google_calls += 1
        return _google_response()

    async with (
        AsyncClient(transport=MockTransport(fail_openai)) as openai_client,
        AsyncClient(transport=MockTransport(respond_google)) as google_client,
    ):
        monkeypatch.setattr(
            model_bindings,
            "OpenAIProvider",
            lambda **_: OpenAIProvider(
                api_key="test", base_url="https://mock.invalid/v1", http_client=openai_client
            ),
        )
        monkeypatch.setattr(
            model_bindings,
            "GoogleProvider",
            lambda **_: GoogleProvider(
                api_key="test", base_url="https://mock.invalid", http_client=google_client
            ),
        )
        settings = NoEnvSettings(openai_api_key="test", google_api_key="test")
        binding = build_agent_model_bindings(settings).tutor
        with override_allow_model_requests(True):
            response = await binding.model.request(
                [ModelRequest(parts=[UserPromptPart(content="offline")])],
                binding.settings,
                ModelRequestParameters(),
            )

    assert openai_calls >= 1
    assert google_calls == 1
    assert response.model_name == "gemini-3.8-flash"


async def test_luna_streams_text_and_usage(monkeypatch: MonkeyPatch) -> None:
    requests: list[dict[str, Any]] = []
    completed = _openai_response().json()
    message = completed["output"][0]
    events = [
        {
            "type": "response.created",
            "sequence_number": 0,
            "response": {**completed, "status": "in_progress", "output": [], "usage": None},
        },
        {
            "type": "response.output_item.added",
            "sequence_number": 1,
            "output_index": 0,
            "item": {**message, "content": []},
        },
        {
            "type": "response.output_text.delta",
            "sequence_number": 2,
            "output_index": 0,
            "content_index": 0,
            "item_id": "msg_offline",
            "delta": "offline",
        },
        {"type": "response.completed", "sequence_number": 3, "response": completed},
    ]
    body = "".join(f"event: {event['type']}\ndata: {json.dumps(event)}\n\n" for event in events)

    def respond(request: Request) -> Response:
        requests.append(json.loads(request.content))
        return Response(200, text=body, headers={"content-type": "text/event-stream"})

    async with AsyncClient(transport=MockTransport(respond)) as client:
        provider = OpenAIProvider(api_key="test", base_url="https://mock.invalid/v1", http_client=client)
        monkeypatch.setattr(model_bindings, "OpenAIProvider", lambda **_: provider)
        settings = NoEnvSettings(openai_api_key="test", google_api_key="test")
        binding = build_agent_model_bindings(settings).tutor
        with override_allow_model_requests(True):
            async with binding.model.request_stream(
                [ModelRequest(parts=[UserPromptPart(content="offline")])],
                binding.settings,
                ModelRequestParameters(),
            ) as stream:
                events_seen = [event async for event in stream]
                result = stream.get()
                usage = stream.usage

    assert requests[0]["model"] == "gpt-6-luna"
    assert requests[0]["stream"] is True
    assert events_seen
    assert any(isinstance(part, TextPart) and part.content == "offline" for part in result.parts)
    assert usage.input_tokens == 3
    assert usage.output_tokens == 2


async def test_luna_streams_tool_call_argument_chunks(monkeypatch: MonkeyPatch) -> None:
    completed = _openai_response().json()
    tool_call = {
        "id": "fc_offline",
        "type": "function_call",
        "status": "completed",
        "call_id": "call_offline",
        "name": "lookup",
        "arguments": '{"query":"safe"}',
    }
    completed["output"] = [tool_call]
    events = [
        {
            "type": "response.created",
            "sequence_number": 0,
            "response": {**completed, "status": "in_progress", "output": [], "usage": None},
        },
        {
            "type": "response.output_item.added",
            "sequence_number": 1,
            "output_index": 0,
            "item": {**tool_call, "arguments": ""},
        },
        {
            "type": "response.function_call_arguments.delta",
            "sequence_number": 2,
            "output_index": 0,
            "item_id": "fc_offline",
            "delta": '{"query":',
        },
        {
            "type": "response.function_call_arguments.delta",
            "sequence_number": 3,
            "output_index": 0,
            "item_id": "fc_offline",
            "delta": '"safe"}',
        },
        {"type": "response.completed", "sequence_number": 4, "response": completed},
    ]
    body = "".join(f"event: {event['type']}\ndata: {json.dumps(event)}\n\n" for event in events)

    def respond(_request: Request) -> Response:
        return Response(200, text=body, headers={"content-type": "text/event-stream"})

    async with AsyncClient(transport=MockTransport(respond)) as client:
        provider = OpenAIProvider(api_key="test", base_url="https://mock.invalid/v1", http_client=client)
        monkeypatch.setattr(model_bindings, "OpenAIProvider", lambda **_: provider)
        settings = NoEnvSettings(openai_api_key="test", google_api_key="test")
        binding = build_agent_model_bindings(settings).composer
        with override_allow_model_requests(True):
            async with binding.model.request_stream(
                [ModelRequest(parts=[UserPromptPart(content="offline")])],
                binding.settings,
                ModelRequestParameters(),
            ) as stream:
                streamed_events = [event async for event in stream]
                result = stream.get()

    deltas = [
        event.delta.args_delta
        for event in streamed_events
        if isinstance(event, PartDeltaEvent) and isinstance(event.delta, ToolCallPartDelta)
    ]
    assert deltas == ['{"query":', '"safe"}']
    assert len(result.parts) == 1
    assert isinstance(result.parts[0], ToolCallPart)
    assert result.parts[0].tool_name == "lookup"
    assert result.parts[0].tool_call_id == "call_offline"
    assert result.parts[0].args_as_dict() == {"query": "safe"}
