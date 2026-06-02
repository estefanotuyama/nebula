"""Intake chat tests — exercise text streaming and the signal_ready_to_plan tool.

The intake agent has ``output_type=str`` and a ``signal_ready_to_plan`` tool
that writes the scope summary into ``_IntakeState.ready_scope``. The
service streams text deltas as ``token`` SSE events, then emits ``ready``
if the tool was called.

Tests use Pydantic AI's ``FunctionModel`` via ``agent.override(model=...)``
so no real provider call is made.
"""

from __future__ import annotations

import json
from collections.abc import AsyncIterator

import pytest
from httpx import AsyncClient
from pydantic_ai.messages import (
    ModelMessage,
    ModelResponse,
    ToolCallPart,
)
from pydantic_ai.models.function import AgentInfo, DeltaToolCall, FunctionModel

import app.learn.service as learn_service
from app.core.exceptions import GenerationError


@pytest.fixture
def intake_agent():
    """Force the lazy module-level intake agent to build with a fake API key
    and expose it for ``agent.override(model=...)``. Resets the cache around
    the test so each gets a fresh agent."""
    from unittest.mock import patch

    with patch.object(learn_service.settings, "OPENAI_API_KEY", "test-key"):
        learn_service._agent = None
        agent = learn_service._get_agent()
        try:
            yield agent
        finally:
            learn_service._agent = None


def _text_stream_fn(deltas: list[str]):
    """Stream function that yields raw text chunks — FunctionModel converts
    each ``str`` yielded into a text-part delta on the wire."""

    async def stream_fn(messages: list[ModelMessage], info: AgentInfo) -> AsyncIterator[str]:
        for delta in deltas:
            yield delta

    return stream_fn


@pytest.mark.asyncio
async def test_learn_chat_streams_tokens(client: AsyncClient, intake_agent):
    """Text-branch reply streams as token events; done(ready=false)."""

    with intake_agent.override(model=FunctionModel(stream_function=_text_stream_fn(["What ", "level?"]))):
        response = await client.post(
            "/learn/chat",
            json={
                "message": "I want to learn TCP/IP",
                "history": [],
                "language": "en",
            },
        )

    assert response.status_code == 200
    assert "event: token" in response.text
    assert '"What "' in response.text
    assert '"level?"' in response.text
    assert "event: done" in response.text
    assert "event: ready" not in response.text
    assert '"ready": false' in response.text


@pytest.mark.asyncio
async def test_learn_chat_emits_ready_with_scope_summary(client: AsyncClient, intake_agent):
    """When the model calls signal_ready_to_plan, emit `ready` with the summary."""

    summary = "Beginner intro to TCP/IP routing."

    # The stream function gets called twice: first the model emits a tool
    # call delta; after the agent executes the tool and feeds back the
    # result, it streams again — emit an empty text to terminate the run.
    async def stream_fn(messages: list[ModelMessage], info: AgentInfo):
        already_called = any(
            isinstance(m, ModelResponse) and any(isinstance(p, ToolCallPart) for p in m.parts)
            for m in messages
        )
        if already_called:
            yield ""
        else:
            yield {
                0: DeltaToolCall(
                    name="signal_ready_to_plan",
                    json_args=json.dumps({"scope_summary": summary}),
                )
            }

    with intake_agent.override(model=FunctionModel(stream_function=stream_fn)):
        response = await client.post(
            "/learn/chat",
            json={
                "message": "Cover all points",
                "history": [{"role": "user", "content": "I need networking basics"}],
                "language": "en",
            },
        )

    assert response.status_code == 200
    assert "event: ready" in response.text
    assert summary in response.text
    assert '"ready": true' in response.text


@pytest.mark.asyncio
async def test_learn_chat_streams_error_on_failure(client: AsyncClient, intake_agent):
    """Provider-side failure surfaces as an SSE `error` event with a
    sanitized message — never the raw exception text."""

    async def boom(messages: list[ModelMessage], info: AgentInfo) -> AsyncIterator[str]:
        raise RuntimeError("Provider exploded")
        yield

    with intake_agent.override(model=FunctionModel(stream_function=boom)):
        response = await client.post(
            "/learn/chat",
            json={"message": "hi", "history": [], "language": "en"},
        )

    assert response.status_code == 200
    assert "event: error" in response.text
    assert "Provider exploded" not in response.text
    assert GenerationError.GENERIC_USER_MESSAGE in response.text
