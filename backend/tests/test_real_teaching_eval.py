import json
from collections.abc import AsyncIterator
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from httpx2 import AsyncClient, MockTransport, Request, Response
from pydantic_ai.messages import ModelRequest, ModelResponse, TextPart, UserPromptPart
from pydantic_ai.models import ModelRequestParameters, override_allow_model_requests
from pydantic_ai.models.function import AgentInfo, FunctionModel
from pydantic_ai.models.openai import OpenAIResponsesModel
from pydantic_ai.providers.openai import OpenAIProvider
from pydantic_ai.usage import RequestUsage

from evals.real_budget import MAX_OUTPUT_TOKENS, RESERVATION, BudgetedModel, BudgetExceeded, BudgetLedger
from evals.real_teaching import _selected_cases, _text_pdf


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
