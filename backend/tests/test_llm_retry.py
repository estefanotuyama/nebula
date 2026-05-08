"""Unit tests for the shared Gemini retry / parse helper."""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from pydantic import BaseModel

from app.core.exceptions import GenerationError
from app.core.llm_retry import _classify_finish_reason, call_with_retry


class _Schema(BaseModel):
    value: str


def _response(parsed: object | None, finish_reason_value: str = "STOP", text: str | None = None):
    """Build a fake Gemini response."""
    mock = MagicMock()
    mock.parsed = parsed
    mock.text = text
    fr = MagicMock()
    fr.value = finish_reason_value
    mock.candidates = [MagicMock()]
    mock.candidates[0].finish_reason = fr
    return mock


# ---------------------------------------------------------------------------
# _classify_finish_reason
# ---------------------------------------------------------------------------


def test_classify_finish_reason_uses_enum_value():
    reason = MagicMock()
    reason.value = "SAFETY"
    assert _classify_finish_reason(reason) == "safety_block"


def test_classify_finish_reason_prohibited_content_is_safety():
    reason = MagicMock()
    reason.value = "PROHIBITED_CONTENT"
    assert _classify_finish_reason(reason) == "safety_block"


def test_classify_finish_reason_max_tokens():
    reason = MagicMock()
    reason.value = "MAX_TOKENS"
    assert _classify_finish_reason(reason) == "token_overflow"


def test_classify_finish_reason_stop():
    reason = MagicMock()
    reason.value = "STOP"
    assert _classify_finish_reason(reason) == "stop"


def test_classify_finish_reason_none():
    assert _classify_finish_reason(None) == "unknown"


# ---------------------------------------------------------------------------
# call_with_retry
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_returns_parsed_on_first_try():
    schema = _Schema(value="ok")
    request = AsyncMock(return_value=_response(parsed=schema))

    result = await call_with_retry(request_fn=request, schema_cls=_Schema, label="t")

    assert result is schema
    assert request.call_count == 1


@pytest.mark.asyncio
async def test_retries_transient_api_errors():
    """First two calls fail with RuntimeError; third succeeds."""
    schema = _Schema(value="ok")
    request = AsyncMock(side_effect=[RuntimeError("flap"), RuntimeError("flap"), _response(parsed=schema)])

    with patch("app.core.llm_retry.asyncio.sleep", new=AsyncMock()) as sleep_mock:
        result = await call_with_retry(request_fn=request, schema_cls=_Schema, label="t")

    assert result is schema
    assert request.call_count == 3
    # Two retries → two backoff sleeps with exponential growth: 2s, 4s
    assert sleep_mock.call_count == 2
    delays = [call.args[0] for call in sleep_mock.call_args_list]
    assert delays[0] == 2.0
    assert delays[1] == 4.0


@pytest.mark.asyncio
async def test_hard_fails_after_max_retries():
    request = AsyncMock(side_effect=RuntimeError("permafail"))

    with (
        patch("app.core.llm_retry.asyncio.sleep", new=AsyncMock()),
        pytest.raises(GenerationError) as exc_info,
    ):
        await call_with_retry(request_fn=request, schema_cls=_Schema, label="t")

    assert "API error" in exc_info.value.message
    # 1 initial + 2 retries
    assert request.call_count == 3


@pytest.mark.asyncio
async def test_safety_block_raises_immediately():
    request = AsyncMock(return_value=_response(parsed=None, finish_reason_value="SAFETY"))

    with pytest.raises(GenerationError) as exc_info:
        await call_with_retry(request_fn=request, schema_cls=_Schema, label="t")

    assert "safety" in exc_info.value.message.lower()
    assert request.call_count == 1


@pytest.mark.asyncio
async def test_token_overflow_raises_immediately():
    request = AsyncMock(return_value=_response(parsed=None, finish_reason_value="MAX_TOKENS"))

    with pytest.raises(GenerationError) as exc_info:
        await call_with_retry(request_fn=request, schema_cls=_Schema, label="t")

    assert "token limit" in exc_info.value.message.lower()
    assert request.call_count == 1


@pytest.mark.asyncio
async def test_fallback_parse_rescues_unparsed_response():
    """parsed=None but response.text holds valid JSON → manual parse succeeds."""
    valid_json = '{"value": "from-text"}'
    request = AsyncMock(return_value=_response(parsed=None, finish_reason_value="STOP", text=valid_json))

    result = await call_with_retry(request_fn=request, schema_cls=_Schema, label="t")

    assert result.value == "from-text"
    assert request.call_count == 1


@pytest.mark.asyncio
async def test_fallback_parse_failure_triggers_retry():
    """Invalid JSON in text triggers retry; second call returns valid parsed."""
    schema = _Schema(value="ok")
    request = AsyncMock(
        side_effect=[
            _response(parsed=None, finish_reason_value="STOP", text="{not valid json"),
            _response(parsed=schema),
        ]
    )

    with patch("app.core.llm_retry.asyncio.sleep", new=AsyncMock()):
        result = await call_with_retry(request_fn=request, schema_cls=_Schema, label="t")

    assert result is schema
    assert request.call_count == 2
