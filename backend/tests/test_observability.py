import json
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, cast
from uuid import uuid4

import logfire
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from logfire.testing import CaptureLogfire
from pydantic_ai import Agent
from pydantic_ai.messages import (
    ModelMessage,
    ModelRequest,
    ModelResponse,
    TextPart,
    ToolCallPart,
    ToolReturnPart,
)
from pydantic_ai.models.function import AgentInfo, FunctionModel
from pydantic_ai.usage import RequestUsage
from pytest import MonkeyPatch
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

import app.main as main_module
from app.canvas import service as canvas_service
from app.core.config import Settings
from app.core.logfire import configure_logfire, drop_fastapi_request_attributes
from app.core.models import User
from app.core.wake_channel import InMemoryStudyEventBus
from app.runs.executor import FakeRunExecutor
from app.runs.lifecycle import RunLifecycle
from app.runs.live_chat import LiveChatHub
from app.runs.models import Run
from app.runs.runtime import RunRuntime
from app.runs.tasks import RunControl
from app.sources.storage import AssetStorage


def test_logfire_bootstrap_closes_content_capture_and_gates_sqlalchemy(monkeypatch: MonkeyPatch) -> None:
    calls: dict[str, list[tuple[tuple[object, ...], dict[str, object]]]] = {}

    def record(name: str) -> Callable[..., None]:
        def capture(*args: object, **kwargs: object) -> None:
            calls.setdefault(name, []).append((args, kwargs))

        return capture

    monkeypatch.setattr(logfire, "configure", record("configure"))
    monkeypatch.setattr(logfire, "instrument_fastapi", record("fastapi"))
    monkeypatch.setattr(logfire, "instrument_httpx", record("httpx"))
    monkeypatch.setattr(logfire, "instrument_pydantic_ai", record("pydantic_ai"))
    monkeypatch.setattr(logfire, "instrument_sqlalchemy", record("sqlalchemy"))
    app = FastAPI()
    engine = cast(AsyncEngine, object())

    assert Settings.model_fields["logfire_sqlalchemy_enabled"].default is False
    assert Settings.model_fields["logfire_pydantic_ai_include_content"].default is False
    default_settings = Settings(
        logfire_token="",
        logfire_sqlalchemy_enabled=False,
        logfire_pydantic_ai_include_content=False,
    )
    configure_logfire(app, engine, default_settings)

    configure_kwargs = calls["configure"][0][1]
    assert {key: value for key, value in configure_kwargs.items() if key != "console"} == {
        "token": None,
        "environment": "development",
        "send_to_logfire": "if-token-present",
        "service_name": "nebula-api",
        "distributed_tracing": False,
    }
    console = configure_kwargs["console"]
    assert isinstance(console, logfire.ConsoleOptions)
    assert console.min_log_level == "warning"
    assert calls["fastapi"][0] == (
        (app,),
        {
            "capture_headers": False,
            "request_attributes_mapper": drop_fastapi_request_attributes,
            "record_send_receive": False,
            "extra_spans": False,
        },
    )
    assert calls["httpx"][0][1] == {
        "capture_all": False,
        "capture_headers": False,
        "capture_request_body": False,
        "capture_response_body": False,
    }
    assert calls["pydantic_ai"][0][1] == {
        "include_content": False,
        "include_binary_content": False,
        "include_model_request_parameters": False,
        "version": 5,
    }
    assert "sqlalchemy" not in calls

    configure_logfire(app, engine, Settings(logfire_token="test-token"))
    assert "sqlalchemy" not in calls

    configure_logfire(
        app,
        engine,
        Settings(
            logfire_sqlalchemy_enabled=True,
            logfire_pydantic_ai_include_content=True,
        ),
    )
    assert calls["sqlalchemy"] == [((), {"engine": engine})]
    assert calls["pydantic_ai"][-1][1] == {
        "include_content": True,
        "include_binary_content": False,
        "include_model_request_parameters": False,
        "version": 5,
    }


def test_fastapi_mapper_drops_values_errors_and_unique_data() -> None:
    sentinel = "private-request-sentinel-7d0a"

    assert (
        drop_fastapi_request_attributes(
            cast(Any, object()),
            {
                "values": {"user_id": sentinel, "body": {"prompt": sentinel}},
                "errors": [{"input": sentinel}],
            },
        )
        is None
    )


async def test_application_bootstrap_instruments_an_actual_http_request(
    capfire: CaptureLogfire,
) -> None:
    async with AsyncClient(
        transport=ASGITransport(app=main_module.app),
        base_url="http://test",
    ) as client:
        response = await client.get("/health")

    assert response.status_code == 200
    spans = capfire.exporter.exported_spans_as_dict(parse_json_attributes=True)
    assert any(
        span["attributes"].get("http.route") == "/health" and span["attributes"].get("http.method") == "GET"
        for span in spans
    ), spans


async def test_application_lifespan_keeps_recovery_inside_the_configured_runtime(
    monkeypatch: MonkeyPatch,
) -> None:
    calls: list[str] = []

    class Runtime:
        async def startup(self) -> None:
            calls.append("startup")

        async def shutdown(self) -> None:
            calls.append("shutdown")

    async def ensure_user() -> None:
        calls.append("user")

    monkeypatch.setattr(main_module, "assert_single_worker", lambda _settings: None)
    monkeypatch.setattr(main_module, "ensure_current_user", ensure_user)
    application = FastAPI()
    application.state.runtime = Runtime()

    async with main_module.lifespan(application):
        assert calls == ["user", "startup"]

    assert calls == ["user", "startup", "shutdown"]


async def test_pydantic_ai_native_topology_metrics_and_privacy(
    capfire: CaptureLogfire,
) -> None:
    secret = "private-model-sentinel-bbb8"
    study_id = uuid4()
    application_run_id = uuid4()
    agent = Agent[None, str](name="telemetry-test", deps_type=type(None))

    @agent.tool_plain
    def secret_tool(value: str) -> str:
        return f"tool result {value} {secret}"

    def model(messages: list[ModelMessage], _info: AgentInfo) -> ModelResponse:
        if not any(
            isinstance(part, ToolReturnPart)
            for message in messages
            if isinstance(message, ModelRequest)
            for part in message.parts
        ):
            return ModelResponse(
                parts=[
                    ToolCallPart(
                        tool_name="secret_tool",
                        args={"value": secret},
                        tool_call_id="privacy-tool-call",
                    )
                ],
                usage=RequestUsage(input_tokens=10, output_tokens=5),
                model_name="gpt-4o",
                provider_name="openai",
                provider_url="https://api.openai.com/v1",
            )
        return ModelResponse(
            parts=[TextPart(f"completion {secret}")],
            usage=RequestUsage(input_tokens=12, output_tokens=6),
            model_name="gpt-4o",
            provider_name="openai",
            provider_url="https://api.openai.com/v1",
        )

    async def stream_model(_messages: list[ModelMessage], _info: AgentInfo):
        yield f"streamed {secret}"

    logfire.instrument_pydantic_ai(
        include_content=False,
        include_binary_content=False,
        include_model_request_parameters=False,
        version=5,
    )
    with logfire.span(
        "run execution",
        study_id=str(study_id),
        run_id=str(application_run_id),
        role="tutor",
    ):
        await agent.run(
            f"prompt {secret}",
            conversation_id=str(study_id),
            model=FunctionModel(model, model_name="privacy-function-model"),
        )
        streaming_agent = Agent[None, str](
            name="streaming-telemetry-test",
            deps_type=type(None),
        )
        async with streaming_agent.run_stream(
            f"stream prompt {secret}",
            conversation_id=str(study_id),
            model=FunctionModel(
                stream_function=stream_model,
                model_name="privacy-stream-function-model",
            ),
        ) as response:
            await response.get_output()

    spans = capfire.exporter.exported_spans_as_dict(parse_json_attributes=True)
    metrics = capfire.get_collected_metrics()
    logs = [record.to_json() for record in capfire.log_exporter.get_finished_logs()]
    exported = json.dumps({"spans": spans, "metrics": metrics, "logs": logs})
    assert secret not in exported

    native = [
        span
        for span in spans
        if span.get("attributes", {}).get("gen_ai.operation.name") in {"invoke_agent", "chat", "execute_tool"}
    ]
    assert {span["attributes"]["gen_ai.operation.name"] for span in native} == {
        "invoke_agent",
        "chat",
        "execute_tool",
    }
    assert all(span["attributes"].get("gen_ai.conversation.id") == str(study_id) for span in native)
    agent_span = next(
        span for span in native if span["attributes"]["gen_ai.operation.name"] == "invoke_agent"
    )
    assert agent_span["attributes"]["gen_ai.agent.call.id"] != str(application_run_id)

    metric_names = {metric["name"] for metric in metrics}
    assert "gen_ai.client.token.usage" in metric_names
    assert "gen_ai.client.operation.time_to_first_chunk" in metric_names
    assert all(span["end_time"] >= span["start_time"] for span in native)


async def test_run_lifecycle_contains_native_tutor_composer_and_first_block_commit(
    db_session: AsyncSession,
    capfire: CaptureLogfire,
    tmp_path: Path,
) -> None:
    secret = "private-run-sentinel-c904"
    logfire.instrument_pydantic_ai(
        include_content=False,
        include_binary_content=False,
        include_model_request_parameters=False,
        version=5,
    )
    bind = db_session.bind
    assert bind is not None
    factory = async_sessionmaker(bind, expire_on_commit=False)
    user = User()
    db_session.add(user)
    await db_session.commit()
    lifecycle = RunLifecycle(
        session_factory=factory,
        wake_channel=InMemoryStudyEventBus(),
        live_chat=LiveChatHub(),
        storage=AssetStorage(str(tmp_path)),
    )
    created = await lifecycle.create_study(
        user_id=user.id,
        message=f"Explain transactions with {secret}",
    )

    await lifecycle.execute_run(
        created.run_id,
        RunControl(),
        FakeRunExecutor(delay_seconds=0),
    )

    spans = capfire.exporter.exported_spans_as_dict(parse_json_attributes=True)
    exported = json.dumps(
        {
            "spans": spans,
            "metrics": capfire.get_collected_metrics(),
            "logs": [record.to_json() for record in capfire.log_exporter.get_finished_logs()],
        }
    )
    assert secret not in exported

    lifecycle_span = next(span for span in spans if span["name"] == "run execution")
    assert (
        lifecycle_span["attributes"]
        | {
            "study_id": str(created.study_id),
            "run_id": str(created.run_id),
            "role": "tutor",
            "outcome": "completed",
        }
        == lifecycle_span["attributes"]
    )
    native = [
        span
        for span in spans
        if span["attributes"].get("gen_ai.operation.name") in {"invoke_agent", "chat", "execute_tool"}
    ]
    assert {span["attributes"].get("gen_ai.agent.name") for span in native} >= {
        "tutor",
        "composer",
    }
    assert all(span["attributes"].get("gen_ai.conversation.id") == str(created.study_id) for span in native)
    assert all(span["context"]["trace_id"] == lifecycle_span["context"]["trace_id"] for span in native)

    first_block = [span for span in spans if span["name"] == "First canvas block committed"]
    assert len(first_block) == 1
    assert (
        first_block[0]["attributes"]
        | {
            "study_id": str(created.study_id),
            "run_id": str(created.run_id),
            "role": "composer",
            "trigger": "message",
        }
        == first_block[0]["attributes"]
    )
    assert isinstance(first_block[0]["attributes"]["latency_seconds"], float)
    tool_span_ids = {
        span["context"]["span_id"]
        for span in native
        if span["attributes"].get("gen_ai.operation.name") == "execute_tool"
    }
    assert first_block[0]["parent"]["span_id"] in tool_span_ids


def test_first_block_latency_includes_pre_start_queue_time(
    capfire: CaptureLogfire,
    monkeypatch: MonkeyPatch,
) -> None:
    created_at = datetime(2026, 8, 30, 12, tzinfo=UTC)
    committed_at = created_at + timedelta(seconds=15)

    class FrozenDateTime(datetime):
        @classmethod
        def now(cls, tz=None):
            assert tz is UTC
            return committed_at

    monkeypatch.setattr(canvas_service, "datetime", FrozenDateTime)
    study_id = uuid4()
    run = Run(
        id=uuid4(),
        trigger="message",
        created_at=created_at,
        started_at=created_at + timedelta(seconds=10),
    )

    canvas_service._record_first_block_latency(run, study_id=study_id, role="composer")

    spans = capfire.exporter.exported_spans_as_dict(parse_json_attributes=True)
    event = next(span for span in spans if span["name"] == "First canvas block committed")
    assert event["attributes"]["latency_seconds"] == 15.0


async def test_swallowed_run_failure_keeps_safe_traceback_coordinates(
    db_session: AsyncSession,
    capfire: CaptureLogfire,
    monkeypatch: MonkeyPatch,
    tmp_path: Path,
) -> None:
    secret = "private-swallowed-run-sentinel-08a1"
    bind = db_session.bind
    assert bind is not None
    factory = async_sessionmaker(bind, expire_on_commit=False)
    user = User()
    db_session.add(user)
    await db_session.commit()
    lifecycle = RunLifecycle(
        session_factory=factory,
        wake_channel=InMemoryStudyEventBus(),
        live_chat=LiveChatHub(),
        storage=AssetStorage(str(tmp_path)),
    )
    created = await lifecycle.create_study(user_id=user.id, message="Explain safe failures")
    executor = FakeRunExecutor(delay_seconds=0)

    def explode() -> None:
        raise RuntimeError(secret)

    async def fail(*_args: object, **_kwargs: object) -> None:
        explode()

    monkeypatch.setattr(executor, "execute", fail)

    await lifecycle.execute_run(created.run_id, RunControl(), executor)

    spans = capfire.exporter.exported_spans_as_dict(parse_json_attributes=True)
    failure = next(span for span in spans if span["name"] == "Run execution failed")
    assert failure["attributes"]["error_type"] == "RuntimeError"
    frames = failure["attributes"]["error_frames"]
    assert len(frames) <= 8
    assert any(frame.startswith(f"{__name__}:explode:") for frame in frames)
    exported = json.dumps(
        {
            "spans": spans,
            "logs": [record.to_json() for record in capfire.log_exporter.get_finished_logs()],
        }
    )
    assert secret not in exported
    failed_run = await db_session.get(Run, created.run_id)
    assert failed_run is not None
    assert failed_run.status == "failed"
    assert failed_run.error_detail == "The run could not be completed."


async def test_planner_uses_study_conversation_correlation(
    db_session: AsyncSession,
    capfire: CaptureLogfire,
    tmp_path: Path,
) -> None:
    logfire.instrument_pydantic_ai(
        include_content=False,
        include_binary_content=False,
        include_model_request_parameters=False,
        version=5,
    )
    bind = db_session.bind
    assert bind is not None
    factory = async_sessionmaker(bind, expire_on_commit=False)
    user = User()
    db_session.add(user)
    await db_session.commit()
    lifecycle = RunLifecycle(
        session_factory=factory,
        wake_channel=InMemoryStudyEventBus(),
        live_chat=LiveChatHub(),
        storage=AssetStorage(str(tmp_path)),
    )
    created = await lifecycle.create_study(
        user_id=user.id,
        message="Help me master database isolation",
    )

    await lifecycle.execute_run(
        created.run_id,
        RunControl(),
        FakeRunExecutor(delay_seconds=0),
    )

    spans = capfire.exporter.exported_spans_as_dict(parse_json_attributes=True)
    planner_spans = [span for span in spans if span["attributes"].get("gen_ai.agent.name") == "planner"]
    assert planner_spans
    assert all(
        span["attributes"].get("gen_ai.conversation.id") == str(created.study_id) for span in planner_spans
    )


async def test_startup_recovery_emits_one_aggregate_sweep(
    db_session: AsyncSession,
    capfire: CaptureLogfire,
    tmp_path: Path,
) -> None:
    bind = db_session.bind
    assert bind is not None
    runtime = RunRuntime(
        session_factory=async_sessionmaker(bind, expire_on_commit=False),
        settings=Settings(fake_model=True, assets_dir=str(tmp_path)),
    )

    await runtime.startup()
    await runtime.shutdown()

    spans = capfire.exporter.exported_spans_as_dict(parse_json_attributes=True)
    recovery = [span for span in spans if span["name"] == "startup recovery"]
    assert len(recovery) == 1
    assert recovery[0]["attributes"]["outcome"] == "completed"
    for count in (
        "recovered_run_count",
        "recovered_job_count",
        "terminal_run_count",
        "interrupted_job_count",
        "failed_source_count",
    ):
        assert recovery[0]["attributes"][count] == 0
