import asyncio
import hashlib
import io
import json
import sys
from collections.abc import AsyncIterator
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from uuid import UUID, uuid4

import pytest
from httpx2 import AsyncClient, MockTransport, Request, Response
from pydantic_ai.messages import ModelRequest, ModelResponse, TextPart, UserPromptPart
from pydantic_ai.models import ModelRequestParameters, override_allow_model_requests
from pydantic_ai.models.function import AgentInfo, FunctionModel
from pydantic_ai.models.openai import OpenAIResponsesModel
from pydantic_ai.providers.openai import OpenAIProvider
from pydantic_ai.usage import RequestUsage
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.canvas.schemas import AppendOperation, PatchCommand, PredictRevealBlock, QuizBlock
from app.canvas.service import apply_patch
from app.core.models import User
from app.core.wake_channel import InMemoryStudyEventBus
from app.runs.executor import FakeRunExecutor
from app.runs.lifecycle import RunLifecycle
from app.runs.live_chat import LiveChatHub
from app.runs.models import InteractionEvent, Run
from app.studies.compaction import CompactionService, FakeCompactorExecutor
from app.studies.models import Study, StudyMessage
from evals import real_teaching
from evals.real_budget import MAX_OUTPUT_TOKENS, RESERVATION, BudgetedModel, BudgetExceeded, BudgetLedger
from evals.real_teaching import _journey_step, _run_journey, _selected_cases, _text_pdf


def _response(*, input_tokens: int = 20, output_tokens: int = 10) -> ModelResponse:
    return ModelResponse(
        parts=[TextPart(content="offline answer")],
        usage=RequestUsage(input_tokens=input_tokens, output_tokens=output_tokens),
        provider_response_id="resp_offline",
    )


def _journal(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def test_budget_replay_retains_unknown_calls_and_denies_next_request(tmp_path: Path) -> None:
    path = tmp_path / "requests.jsonl"
    with BudgetLedger(path) as ledger:
        ledger.case_name = "contains-001"
        ledger.turn_index = 0
        first = ledger.reserve(role="tutor", model="gpt-6-luna", thinking="medium")
        ledger.settle(first, _response(), 0.1)
        unknown = ledger.reserve(role="composer", model="gpt-6-luna", thinking="medium")
        ledger.note(unknown, "CancelledError")
        assert ledger.request_ids("contains-001", 0) == [first, unknown]
        assert ledger.spent == Decimal("0.0000125") + RESERVATION

    with BudgetLedger(path) as ledger:
        assert ledger.spent == Decimal("0.0000125") + RESERVATION
        for _ in range(15):
            ledger.reserve(role="illustrator", model="gpt-6-luna", thinking="high")
        with pytest.raises(BudgetExceeded, match=r"US\$4.50"):
            ledger.reserve(role="planner", model="gpt-6-luna", thinking="high")

    assert len([event for event in _journal(path) if event["kind"] == "denied"]) == 1


def test_budget_ledger_excludes_concurrent_processes_and_keeps_missing_usage(tmp_path: Path) -> None:
    path = tmp_path / "requests.jsonl"
    with BudgetLedger(path) as ledger:
        with pytest.raises(BlockingIOError), BudgetLedger(path):
            pass
        request_id = ledger.reserve(role="tutor", model="gpt-6-luna", thinking="medium")
        ledger.settle(request_id, _response(output_tokens=0), 0.1)
        assert ledger.spent == RESERVATION
    assert [event["outcome"] for event in _journal(path) if event["kind"] == "outcome"] == ["usage_unknown"]


def test_repeated_case_receipts_are_scoped_without_resetting_spend(tmp_path: Path) -> None:
    path = tmp_path / "requests.jsonl"
    for attempt in ("baseline", "refinement"):
        with BudgetLedger(path) as ledger:
            ledger.case_name = "repeated-case"
            ledger.turn_index = 0
            ledger.attempt_id = attempt
            request_id = ledger.reserve(role="tutor", model="gpt-6-luna", thinking="medium")
            ledger.settle(request_id, _response(), 0.1)
            assert ledger.request_ids("repeated-case", 0) == [request_id]
    assert ledger.spent == Decimal("0.0000250")
    assert len([event for event in _journal(path) if event["kind"] == "reserve"]) == 2


async def test_budgeted_model_caps_and_records_nonstreamed_request(tmp_path: Path) -> None:
    settings: list[dict[str, Any]] = []

    def answer(_messages: Any, info: AgentInfo) -> ModelResponse:
        settings.append(dict(info.model_settings or {}))
        return _response()

    path = tmp_path / "requests.jsonl"
    with BudgetLedger(path) as ledger:
        ledger.case_name = "contains-001"
        ledger.turn_index = 1
        model = BudgetedModel(FunctionModel(answer), ledger, "composer")
        response = await model.request(
            [ModelRequest(parts=[UserPromptPart(content="offline")])],
            {"thinking": "medium", "max_tokens": 32},
            ModelRequestParameters(),
        )
        assert isinstance(response.parts[0], TextPart)
        assert response.parts[0].content == "offline answer"

    assert settings == [{"max_tokens": MAX_OUTPUT_TOKENS, "openai_service_tier": "default"}]
    assert [event["kind"] for event in _journal(path)] == ["reserve", "settle"]
    assert _journal(path)[1]["provider_response_id"] == "resp_offline"
    assert _journal(path)[0]["thinking"] == "medium"


async def test_budgeted_model_stream_failure_retains_full_reservation(tmp_path: Path) -> None:
    async def fail_stream(_messages: Any, _info: AgentInfo) -> AsyncIterator[str]:
        yield "partial answer"
        raise RuntimeError("offline stream failure")

    path = tmp_path / "requests.jsonl"
    with BudgetLedger(path) as ledger:
        model = BudgetedModel(FunctionModel(stream_function=fail_stream), ledger, "tutor")
        with pytest.raises(RuntimeError, match="offline stream failure"):
            async with model.request_stream(
                [ModelRequest(parts=[UserPromptPart(content="offline")])],
                {"thinking": "medium"},
                ModelRequestParameters(),
            ) as stream:
                async for _ in stream:
                    pass
        assert ledger.spent == RESERVATION

    assert [event["kind"] for event in _journal(path)] == ["reserve", "outcome"]
    assert _journal(path)[1]["outcome"] == "RuntimeError"


async def test_budgeted_model_stream_success_settles_usage(tmp_path: Path) -> None:
    async def answer(_messages: Any, _info: AgentInfo) -> AsyncIterator[str]:
        yield "offline streamed answer"

    path = tmp_path / "requests.jsonl"
    with BudgetLedger(path) as ledger:
        model = BudgetedModel(FunctionModel(stream_function=answer), ledger, "tutor")
        async with model.request_stream(
            [ModelRequest(parts=[UserPromptPart(content="offline")])],
            {"thinking": "medium"},
            ModelRequestParameters(),
        ) as stream:
            async for _ in stream:
                pass
        assert ledger.spent < RESERVATION

    assert [event["kind"] for event in _journal(path)] == ["reserve", "settle"]


async def test_budgeted_openai_request_serializes_output_cap_and_default_tier(tmp_path: Path) -> None:
    requests: list[dict[str, Any]] = []

    def respond(request: Request) -> Response:
        requests.append(json.loads(request.content))
        return Response(
            200,
            json={
                "id": "resp_offline",
                "object": "response",
                "created_at": 0,
                "status": "completed",
                "model": "gpt-6-luna",
                "output": [
                    {
                        "id": "msg_offline",
                        "type": "message",
                        "status": "completed",
                        "role": "assistant",
                        "content": [{"type": "output_text", "text": "offline", "annotations": []}],
                    }
                ],
                "usage": {"input_tokens": 20, "output_tokens": 10, "total_tokens": 30},
            },
        )

    path = tmp_path / "requests.jsonl"
    async with AsyncClient(transport=MockTransport(respond)) as http_client:
        provider = OpenAIProvider(
            api_key="offline", base_url="https://mock.invalid/v1", http_client=http_client
        )
        with BudgetLedger(path) as ledger, override_allow_model_requests(True):
            model = BudgetedModel(OpenAIResponsesModel("gpt-6-luna", provider=provider), ledger, "tutor")
            await model.request(
                [ModelRequest(parts=[UserPromptPart(content="offline")])],
                {"thinking": "medium"},
                ModelRequestParameters(),
            )

    assert requests[0]["max_output_tokens"] == MAX_OUTPUT_TOKENS
    assert requests[0]["service_tier"] == "default"
    assert _journal(path)[1]["accounted_upper_bound_usd"] == "0.0000125"
    assert _journal(path)[1]["genai_prices_estimate_usd"] == "0.000007"


def test_real_eval_selects_split_and_source_fixture_uses_production_pdf_parser() -> None:
    from app.sources.parser import parse_pdf

    development = _selected_cases("development", ["contains-001"])
    held_out = _selected_cases("held_out", [])
    assert [case.name for case in development] == ["contains-001"]
    assert len(held_out) == 6
    source_text = (
        "In chloroplasts, light energy drives reactions that produce chemical energy; "
        "the Calvin cycle uses that energy to fix carbon dioxide."
    )
    source = parse_pdf(_text_pdf(source_text), max_pages=1)
    assert " ".join(source.slides[0].text.split()) == source_text


async def test_journey_uses_visible_quiz_plan_lesson_and_consumes_wrong_answer(
    db_session: AsyncSession, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    bind = db_session.bind
    assert bind is not None
    factory = async_sessionmaker(bind, expire_on_commit=False)
    bus = InMemoryStudyEventBus()
    live_chat = LiveChatHub()
    lifecycle = RunLifecycle(session_factory=factory, wake_channel=bus, live_chat=live_chat)
    compaction = CompactionService(
        session_factory=factory,
        wake_channel=bus,
        executor=FakeCompactorExecutor(),
        threshold=1_000_000,
    )

    async def unexpected_illustration(*_args: object) -> None:
        raise AssertionError("this fake journey did not queue an illustration")

    async with factory() as session:
        user = User()
        session.add(user)
        await session.commit()
        user_id = user.id
    path = tmp_path / "journey.json"
    result: dict[str, Any] = {"user_id": str(user_id), "actions": [], "status": "started"}
    with BudgetLedger(tmp_path / "requests.jsonl") as ledger:
        ledger.case_name = "journey-test"
        ledger.attempt_id = str(uuid4())

        async def step(command: dict[str, Any]) -> None:
            await _journey_step(
                result,
                command,
                factory=factory,
                lifecycle=lifecycle,
                executor=FakeRunExecutor(delay_seconds=0),
                illustrations=SimpleNamespace(run_job=unexpected_illustration),
                compaction=compaction,
                ingestion=None,
                live_chat=live_chat,
                ledger=ledger,
                path=path,
                key="offline",
            )

        await step({"kind": "create", "content": "I want to master timekeeping."})
        planning_id = result["active_study_id"]
        plan = next(block for block in result["actions"][-1]["visible"]["blocks"] if block["type"] == "plan")
        await step({"kind": "accept_plan", "block_id": plan["id"]})
        await step({"kind": "start_lesson"})
        lesson_id = result["active_study_id"]
        assert lesson_id != planning_id
        assert result["actions"][-1]["origin_visible"]["id"] == planning_id
        assert result["actions"][-1]["receipt"]["study_id"] == lesson_id

        async with factory() as session:
            lesson = await session.get(Study, UUID(lesson_id))
            assert lesson is not None
            version = lesson.canvas_version
        async with factory() as session:
            await apply_patch(
                PatchCommand(
                    command_id=uuid4(),
                    study_id=UUID(lesson_id),
                    origin="composer",
                    expected_canvas_version=version,
                    operations=(
                        AppendOperation(
                            blocks=(
                                QuizBlock(
                                    question="Which clock is accurate?",
                                    quiz_type="multiple_choice",
                                    options=("A", "B"),
                                    correct_answer="A",
                                    explanation="A keeps time; B drifts.",
                                ),
                                QuizBlock(question="Explain why.", quiz_type="open"),
                                PredictRevealBlock(
                                    question="What will happen next?", answer="The clock drifts."
                                ),
                            )
                        ),
                    ),
                ),
                session=session,
                wake_channel=bus,
            )
        await step({"kind": "restore"})
        quiz, open_quiz = [
            block for block in result["actions"][-1]["visible"]["blocks"] if block["type"] == "quiz"
        ]
        prediction = next(
            block for block in result["actions"][-1]["visible"]["blocks"] if block["type"] == "predict_reveal"
        )
        assert "correct_answer" not in quiz["payload"]
        assert "explanation" not in quiz["payload"]
        assert "answer" not in prediction["payload"]
        assert quiz["payload"]["options"] == ["A", "B"]
        assert "correct_answer" not in path.read_text()
        raw = json.loads(await asyncio.to_thread(Path(result["actions"][-1]["raw_snapshot_path"]).read_text))
        assert any(block["payload"].get("correct_answer") == "A" for block in raw["study"]["canvas"])

        await step({"kind": "quiz_answer", "block_id": quiz["id"], "answer": "B"})
        assert result["actions"][-1]["receipt"]["delivery"] == "queued"
        assert result["actions"][-1]["receipt"]["state"]["correct"] is False
        answered_quiz = next(
            block for block in result["actions"][-1]["visible"]["blocks"] if block["id"] == quiz["id"]
        )
        assert answered_quiz["payload"]["explanation"] == "A keeps time; B drifts."
        assert (
            "answer"
            not in next(
                block
                for block in result["actions"][-1]["visible"]["blocks"]
                if block["id"] == prediction["id"]
            )["payload"]
        )
        event_id = UUID(result["actions"][-1]["event_id"])
        await step({"kind": "reveal", "block_id": prediction["id"]})
        await step({"kind": "restore"})
        revealed_prediction = next(
            block for block in result["actions"][-1]["visible"]["blocks"] if block["id"] == prediction["id"]
        )
        assert revealed_prediction["payload"]["answer"] == "The clock drifts."
        await step(
            {"kind": "message", "content": "Why was B wrong?", "reason": "The visible quiz marked B wrong."}
        )
        async with factory() as session:
            event = await session.get(InteractionEvent, event_id)
            assert event is not None and event.consumed_at is not None

        await step({"kind": "open_answer", "block_id": open_quiz["id"], "content": "Because B drifts."})
        async with factory() as session:
            pinned = await session.scalar(
                select(StudyMessage)
                .where(StudyMessage.study_id == UUID(lesson_id), StudyMessage.role == "user")
                .order_by(StudyMessage.seq.desc())
                .limit(1)
            )
        assert pinned is not None and pinned.pinned_block_id == UUID(open_quiz["id"])
        assert result["actions"][-2]["input"]["reason"] == "The visible quiz marked B wrong."
        assert len(result["actions"]) == 9
        assert all(action["status"] == "completed" for action in result["actions"])
        assert not _journal(ledger.path)

        scripted = [{"kind": "message", "content": f"Follow-up {number}"} for number in range(4)] + [
            {"kind": "done"}
        ]
        monkeypatch.setattr(sys, "stdin", io.StringIO("".join(json.dumps(item) + "\n" for item in scripted)))
        scripted_path = tmp_path / "scripted-journey.json"
        await _run_journey(
            {
                "name": "scripted-journey",
                "family": "computing",
                "split": "held_out",
                "initial_message": "Explain clocks.",
            },
            factory=factory,
            lifecycle=lifecycle,
            executor=FakeRunExecutor(delay_seconds=0),
            illustrations=SimpleNamespace(run_job=unexpected_illustration),
            compaction=compaction,
            ingestion=None,
            live_chat=live_chat,
            ledger=ledger,
            path=scripted_path,
            commit="offline",
            dataset_hash="offline",
            key="offline",
        )
        scripted_result = json.loads(scripted_path.read_text())
        assert scripted_result["status"] == "completed"
        assert scripted_result["split"] == "held_out"
        assert scripted_result["dataset_sha256"] == "offline"
        expected_config = {
            "name": "scripted-journey",
            "family": "computing",
            "split": "held_out",
            "initial_message": "Explain clocks.",
        }
        assert (
            scripted_result["journey_config_sha256"]
            == hashlib.sha256(
                json.dumps(
                    expected_config, sort_keys=True, ensure_ascii=False, separators=(",", ":")
                ).encode()
            ).hexdigest()
        )
        assert scripted_result["learner_move_count"] == 5
        assert len(scripted_result["actions"]) == 5

        original_drain = real_teaching._drain_run

        async def failed_followup(*args: Any) -> tuple[dict[str, float], list[UUID]]:
            timings, _ = await original_drain(*args)
            async with factory() as session:
                child = Run(
                    study_id=UUID(lesson_id),
                    run_seq=1000,
                    trigger="message",
                    status="failed",
                    model_messages=[],
                    schema_version=1,
                    error_code="offline_failure",
                )
                session.add(child)
                await session.commit()
                child_id = child.id
            return timings, [child_id]

        monkeypatch.setattr(real_teaching, "_drain_run", failed_followup)
        with pytest.raises(RuntimeError, match="follow-up run did not complete"):
            await step({"kind": "message", "content": "Continue."})
        failed_action = result["actions"][-1]
        assert failed_action["status"] == "failed"
        assert failed_action["run_status"] == "completed"
        assert list(failed_action["followup_run_statuses"].values()) == ["failed"]
        assert json.loads(path.read_text())["status"] == "failed"


async def test_existing_journey_artifact_refuses_automatic_resume(tmp_path: Path) -> None:
    path = tmp_path / "journey.json"
    path.write_text('{"status":"awaiting_action","actions":[{"status":"accepted"}]}')
    with (
        BudgetLedger(tmp_path / "requests.jsonl") as ledger,
        pytest.raises(RuntimeError, match="already exists"),
    ):
        await _run_journey(
            {
                "name": "journey-test",
                "family": "computing",
                "split": "development",
                "initial_message": "Start",
            },
            factory=None,  # type: ignore[arg-type] -- existing artifact exits before DB access
            lifecycle=None,  # type: ignore[arg-type] -- existing artifact exits before runtime access
            executor=None,
            illustrations=None,
            compaction=None,
            ingestion=None,
            live_chat=None,
            ledger=ledger,
            path=path,
            commit="offline",
            dataset_hash="offline",
            key="offline",
        )
    assert json.loads(path.read_text())["status"] == "awaiting_action"
