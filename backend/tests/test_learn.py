from types import SimpleNamespace

import pytest
from httpx import AsyncClient


def _content_chunk(text: str) -> SimpleNamespace:
    """Build a streaming chunk that carries content but no tool call."""
    return SimpleNamespace(
        choices=[
            SimpleNamespace(
                delta=SimpleNamespace(content=text, tool_calls=None),
            ),
        ]
    )


def _tool_call_chunk(name: str | None = None, arguments: str | None = None) -> SimpleNamespace:
    """Build a streaming chunk that carries a tool-call delta but no content."""
    return SimpleNamespace(
        choices=[
            SimpleNamespace(
                delta=SimpleNamespace(
                    content=None,
                    tool_calls=[
                        SimpleNamespace(
                            index=0,
                            id="call_1",
                            function=SimpleNamespace(name=name, arguments=arguments),
                        )
                    ],
                ),
            )
        ]
    )


class _FakeOpenAIStream:
    def __init__(self, chunks: list[SimpleNamespace]):
        self._chunks = chunks
        self._index = 0

    def __aiter__(self):
        return self

    async def __anext__(self):
        if self._index >= len(self._chunks):
            raise StopAsyncIteration
        chunk = self._chunks[self._index]
        self._index += 1
        return chunk


class _FakeCompletions:
    def __init__(self, chunks: list[SimpleNamespace] | None = None, error: Exception | None = None):
        self.chunks = chunks or []
        self.error = error
        self.last_create_kwargs: dict | None = None

    async def create(self, **kwargs):
        self.last_create_kwargs = kwargs
        if self.error:
            raise self.error
        return _FakeOpenAIStream(self.chunks)


class _FakeAsyncOpenAI:
    completions = _FakeCompletions([_content_chunk("What "), _content_chunk("level?")])

    def __init__(self, api_key: str):
        self.chat = SimpleNamespace(completions=self.completions)


@pytest.mark.asyncio
async def test_learn_chat_streams_tokens(client: AsyncClient, monkeypatch):
    monkeypatch.setattr("app.learn.service.AsyncOpenAI", _FakeAsyncOpenAI)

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
    # Tokens stream through one delta at a time; check both fragments.
    assert '"What "' in response.text
    assert '"level?"' in response.text
    assert "event: done" in response.text
    # No tool call in this stream → no ready event.
    assert "event: ready" not in response.text
    assert '"ready": false' in response.text


@pytest.mark.asyncio
async def test_learn_chat_streams_error_on_openai_failure(
    client: AsyncClient,
    monkeypatch,
):
    class FailingAsyncOpenAI(_FakeAsyncOpenAI):
        completions = _FakeCompletions(error=RuntimeError("OpenAI failed"))

    monkeypatch.setattr("app.learn.service.AsyncOpenAI", FailingAsyncOpenAI)

    response = await client.post(
        "/learn/chat",
        json={
            "message": "I want to learn TCP/IP",
            "history": [],
            "language": "en",
        },
    )

    assert response.status_code == 200
    assert "event: error" in response.text
    assert "OpenAI failed" in response.text


@pytest.mark.asyncio
async def test_learn_chat_emits_ready_with_scope_summary_on_tool_call(
    client: AsyncClient,
    monkeypatch,
):
    """When the model calls signal_ready_to_plan, emit `ready` with the summary."""

    class ReadyAsyncOpenAI(_FakeAsyncOpenAI):
        completions = _FakeCompletions(
            [
                _content_chunk("Got it. "),
                _tool_call_chunk(name="signal_ready_to_plan", arguments='{"scope_summary":'),
                _tool_call_chunk(arguments=' "Beginner intro to TCP/IP routing."}'),
            ]
        )

    monkeypatch.setattr("app.learn.service.AsyncOpenAI", ReadyAsyncOpenAI)

    response = await client.post(
        "/learn/chat",
        json={
            "message": "Cover all points",
            "history": [{"role": "user", "content": "I need networking basics"}],
            "language": "en",
        },
    )

    assert response.status_code == 200
    assert "Got it." in response.text
    assert "event: ready" in response.text
    assert "Beginner intro to TCP/IP routing." in response.text
    assert '"ready": true' in response.text


@pytest.mark.asyncio
async def test_learn_chat_passes_signal_tool_to_openai(
    client: AsyncClient,
    monkeypatch,
):
    """The tool definition must reach OpenAI so the model knows it's available."""
    completions = _FakeCompletions([_content_chunk("ok")])

    class ToolAsyncOpenAI(_FakeAsyncOpenAI):
        pass

    ToolAsyncOpenAI.completions = completions
    monkeypatch.setattr("app.learn.service.AsyncOpenAI", ToolAsyncOpenAI)

    await client.post(
        "/learn/chat",
        json={"message": "hi", "history": [], "language": "en"},
    )

    assert completions.last_create_kwargs is not None
    tools = completions.last_create_kwargs.get("tools")
    assert tools is not None
    assert tools[0]["function"]["name"] == "signal_ready_to_plan"
    assert completions.last_create_kwargs.get("tool_choice") == "auto"


@pytest.mark.asyncio
async def test_learn_chat_handles_unparsable_tool_arguments(
    client: AsyncClient,
    monkeypatch,
):
    """Malformed tool args still emit ready (model decided to signal) with empty summary."""

    class GarbledAsyncOpenAI(_FakeAsyncOpenAI):
        completions = _FakeCompletions(
            [
                _tool_call_chunk(name="signal_ready_to_plan", arguments="{not valid json"),
            ]
        )

    monkeypatch.setattr("app.learn.service.AsyncOpenAI", GarbledAsyncOpenAI)

    response = await client.post(
        "/learn/chat",
        json={"message": "go", "history": [], "language": "en"},
    )

    assert response.status_code == 200
    assert "event: ready" in response.text
    assert '"ready": true' in response.text
