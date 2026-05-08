from types import SimpleNamespace

import pytest
from httpx import AsyncClient


class _FakeOpenAIStream:
    def __init__(self, tokens: list[str]):
        self._tokens = tokens
        self._index = 0

    def __aiter__(self):
        return self

    async def __anext__(self):
        if self._index >= len(self._tokens):
            raise StopAsyncIteration
        token = self._tokens[self._index]
        self._index += 1
        return SimpleNamespace(
            choices=[
                SimpleNamespace(delta=SimpleNamespace(content=token)),
            ]
        )


class _FakeCompletions:
    def __init__(self, tokens: list[str] | None = None, error: Exception | None = None):
        self.tokens = tokens or []
        self.error = error

    async def create(self, **kwargs):
        if self.error:
            raise self.error
        return _FakeOpenAIStream(self.tokens)


class _FakeAsyncOpenAI:
    completions = _FakeCompletions(["What ", "level?"])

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
    assert "What level?" in response.text
    assert "event: done" in response.text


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
async def test_learn_chat_hides_ready_marker_and_emits_ready(
    client: AsyncClient,
    monkeypatch,
):
    class ReadyAsyncOpenAI(_FakeAsyncOpenAI):
        completions = _FakeCompletions(
            ["I have enough context. ", "[[READY", "_TO_GENERATE]]"]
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
    assert "[[READY_TO_GENERATE]]" not in response.text
    assert "context." in response.text
    assert "event: ready" in response.text
    assert '"ready": true' in response.text
