"""Worker-level tests: schema dispatch, degradation, and fanout cap.

These tests mock the ``AsyncOpenAI`` client so they cover what's unique to
the worker layer: each block type gets the right tool/schema, permanent
failures degrade to a TextBlock instead of killing the section, and the
fanout semaphore caps concurrent in-flight calls.

The same code path runs against OpenAI today (default) and DeepSeek when
``WORKER_BASE_URL`` is set — both are OpenAI-API-compatible, so a single
mock shape covers both providers.
"""

import asyncio
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from openai import ContentFilterFinishReasonError, LengthFinishReasonError, OpenAIError

from app.generation.schemas import (
    CalloutBlock,
    KeyPointsBlock,
    KeyPointsItem,
    TextBlock,
)
from app.generation.workers import SCHEMA_BY_TYPE, WorkerContext, render_block, render_block_group
from app.learn.schemas import PlannedBlock


def _configure_settings(mock_settings):
    mock_settings.OPENAI_API_KEY = "test-openai-key"
    mock_settings.WORKER_API_KEY = ""  # falls back to OPENAI_API_KEY
    mock_settings.WORKER_BASE_URL = None
    mock_settings.WORKER_MODEL = "gpt-4o-mini"
    mock_settings.WORKER_TEMPERATURE = 0.0
    mock_settings.WORKER_MAX_TOKENS = 1500
    mock_settings.GENERATION_FANOUT_CONCURRENCY = 4


def _make_completion(block):
    """Shape an OpenAI ChatCompletion mock with one tool_call carrying ``block``
    as the parsed arguments — what ``client.chat.completions.parse`` returns
    when given a forced tool_choice."""
    completion = MagicMock()
    completion.choices = [MagicMock()]
    message = MagicMock()
    tool_call = MagicMock()
    tool_call.function.parsed_arguments = block
    message.tool_calls = [tool_call]
    completion.choices[0].message = message
    return completion


@pytest.fixture
def mock_openai():
    """Patch the AsyncOpenAI class so ``AsyncOpenAI(...)`` returns a mock client
    with an AsyncMock ``chat.completions.parse``."""
    with patch("app.generation.workers.AsyncOpenAI") as mock_cls:
        client = MagicMock()
        client.chat.completions.parse = AsyncMock()
        mock_cls.return_value = client
        yield client


@pytest.fixture(autouse=True)
def reset_fanout_semaphore():
    """Each test reconstructs the module-level semaphore against fresh settings."""
    import app.generation.workers as workers

    workers._fanout_semaphore = None
    yield
    workers._fanout_semaphore = None


def _ctx() -> WorkerContext:
    return WorkerContext(
        language="English",
        transcript=[{"role": "user", "content": "Teach me X"}],
        study_title="Study",
        scope_summary="scope",
        core_insight="insight",
        section_heading="Section 1",
        learning_goal="goal",
        concepts=["a"],
        sibling_briefs=[],
    )


def test_schema_by_type_covers_every_planned_block_type():
    """Every value in ``PLANNED_BLOCK_TYPES`` must map to a Pydantic class.

    PLANNED_BLOCK_TYPES is derived from ``PlannedBlockType`` (a Literal) via
    get_args(), so adding a new block type means editing one place — and
    this test catches the dispatcher drifting from it.
    """
    from app.learn.schemas import PLANNED_BLOCK_TYPES

    dispatch_types = set(SCHEMA_BY_TYPE.keys())
    assert dispatch_types == PLANNED_BLOCK_TYPES, (
        f"SCHEMA_BY_TYPE is out of sync with PLANNED_BLOCK_TYPES. "
        f"Missing: {PLANNED_BLOCK_TYPES - dispatch_types}. "
        f"Extra: {dispatch_types - PLANNED_BLOCK_TYPES}."
    )


@pytest.mark.asyncio
async def test_render_block_dispatches_callout_schema(mock_openai):
    """For a callout brief, the worker must force a CalloutBlock tool call."""
    with patch("app.generation.workers.settings") as mock_settings:
        _configure_settings(mock_settings)

        callout = CalloutBlock(
            id="blk_tmp", order=1, variant="definition", content="A merge combines two adjacent tokens."
        )
        mock_openai.chat.completions.parse.return_value = _make_completion(callout)

        result = await render_block(
            PlannedBlock(type="callout", brief="Define 'merge'."),
            _ctx(),
        )

    assert isinstance(result, CalloutBlock)
    call_kwargs = mock_openai.chat.completions.parse.call_args.kwargs
    assert call_kwargs["model"] == "gpt-4o-mini"
    assert call_kwargs["max_tokens"] == 1500
    assert call_kwargs["temperature"] == 0.0
    # Forced tool_choice points at the correct schema name.
    assert call_kwargs["tool_choice"]["function"]["name"] == "CalloutBlock"
    # Tools list has exactly one entry — the narrow per-block schema.
    assert len(call_kwargs["tools"]) == 1
    assert call_kwargs["tools"][0]["function"]["name"] == "CalloutBlock"
    assert call_kwargs["tools"][0]["function"]["strict"] is True


@pytest.mark.asyncio
async def test_render_block_dispatches_key_points_schema(mock_openai):
    with patch("app.generation.workers.settings") as mock_settings:
        _configure_settings(mock_settings)

        block = KeyPointsBlock(id="blk_tmp", order=1, items=[KeyPointsItem(text="one")])
        mock_openai.chat.completions.parse.return_value = _make_completion(block)

        result = await render_block(
            PlannedBlock(type="key_points", brief="Summarize three rules."),
            _ctx(),
        )

    assert isinstance(result, KeyPointsBlock)
    call_kwargs = mock_openai.chat.completions.parse.call_args.kwargs
    assert call_kwargs["tool_choice"]["function"]["name"] == "KeyPointsBlock"


@pytest.mark.asyncio
async def test_render_block_degrades_to_text_on_permanent_failure(mock_openai):
    """When retries are exhausted on a transient error, the worker returns a
    TextBlock containing the brief — the section still renders."""
    with patch("app.generation.workers.settings") as mock_settings:
        _configure_settings(mock_settings)

        mock_openai.chat.completions.parse.side_effect = OpenAIError("boom")

        with patch("app.generation.workers.asyncio.sleep", new=AsyncMock()):
            result = await render_block(
                PlannedBlock(type="callout", brief="Define 'merge'."),
                _ctx(),
            )

    assert isinstance(result, TextBlock)
    assert result.content == "Define 'merge'."
    # 1 initial + 2 retries
    assert mock_openai.chat.completions.parse.call_count == 3


@pytest.mark.asyncio
async def test_render_block_degrades_on_length_cap(mock_openai):
    """LengthFinishReasonError fails fast — retrying with the same cap won't
    help — and degrades to TextBlock."""
    with patch("app.generation.workers.settings") as mock_settings:
        _configure_settings(mock_settings)

        mock_openai.chat.completions.parse.side_effect = LengthFinishReasonError(completion=MagicMock())

        result = await render_block(
            PlannedBlock(type="text", brief="Cover the basics."),
            _ctx(),
        )

    assert isinstance(result, TextBlock)
    assert result.content == "Cover the basics."
    # No retry on length cap.
    assert mock_openai.chat.completions.parse.call_count == 1


@pytest.mark.asyncio
async def test_render_block_degrades_on_content_filter(mock_openai):
    """Safety blocks (ContentFilterFinishReasonError) fail fast and degrade."""
    with patch("app.generation.workers.settings") as mock_settings:
        _configure_settings(mock_settings)

        mock_openai.chat.completions.parse.side_effect = ContentFilterFinishReasonError()

        result = await render_block(
            PlannedBlock(type="text", brief="Cover the basics."),
            _ctx(),
        )

    assert isinstance(result, TextBlock)
    assert result.content == "Cover the basics."
    assert mock_openai.chat.completions.parse.call_count == 1


@pytest.mark.asyncio
async def test_render_block_uses_worker_base_url_when_set(mock_openai):
    """Setting WORKER_BASE_URL routes the openai SDK to a compatible provider
    (DeepSeek, vLLM, LiteLLM) without changing call-site code. For DeepSeek
    we also disable thinking — without that, forced tool_choice returns 400
    ('Thinking mode does not support this tool_choice')."""
    with patch("app.generation.workers.settings") as mock_settings:
        _configure_settings(mock_settings)
        mock_settings.WORKER_BASE_URL = "https://api.deepseek.com/beta"
        mock_settings.WORKER_API_KEY = "test-deepseek-key"
        mock_settings.WORKER_MODEL = "deepseek-v4-pro"

        block = TextBlock(id="blk_tmp", order=1, content="hello", style="default")
        mock_openai.chat.completions.parse.return_value = _make_completion(block)

        # Re-patch AsyncOpenAI to capture init kwargs.
        with patch("app.generation.workers.AsyncOpenAI") as openai_cls:
            openai_cls.return_value = mock_openai
            await render_block(PlannedBlock(type="text", brief="say hi"), _ctx())

            init_kwargs = openai_cls.call_args.kwargs
            assert init_kwargs["api_key"] == "test-deepseek-key"
            assert init_kwargs["base_url"] == "https://api.deepseek.com/beta"

    call_kwargs = mock_openai.chat.completions.parse.call_args.kwargs
    assert call_kwargs["model"] == "deepseek-v4-pro"
    # DeepSeek-specific: thinking disabled via extra_body. Without this,
    # the API rejects our forced tool_choice with 400.
    assert call_kwargs["extra_body"] == {"thinking": {"type": "disabled"}}


@pytest.mark.asyncio
async def test_render_block_default_openai_does_not_send_deepseek_extras(mock_openai):
    """Default OpenAI base_url must NOT receive DeepSeek-specific kwargs —
    OpenAI's API rejects unknown top-level fields."""
    with patch("app.generation.workers.settings") as mock_settings:
        _configure_settings(mock_settings)  # WORKER_BASE_URL is None
        block = TextBlock(id="blk_tmp", order=1, content="hello", style="default")
        mock_openai.chat.completions.parse.return_value = _make_completion(block)

        await render_block(PlannedBlock(type="text", brief="say hi"), _ctx())

    call_kwargs = mock_openai.chat.completions.parse.call_args.kwargs
    assert "extra_body" not in call_kwargs


@pytest.mark.asyncio
async def test_render_block_group_propagates_sibling_briefs(mock_openai):
    """Each worker in a group sees its peers' briefs (but not its own)."""
    with patch("app.generation.workers.settings") as mock_settings:
        _configure_settings(mock_settings)

        captured_siblings: list[list[tuple[str, str]]] = []

        async def fake_render(plan, ctx):
            captured_siblings.append(list(ctx.sibling_briefs))
            return TextBlock(id="blk_tmp", order=1, content=plan.brief, style="default")

        with patch("app.generation.workers.render_block", new=AsyncMock(side_effect=fake_render)):
            planned = [
                PlannedBlock(type="text", brief="brief number one"),
                PlannedBlock(type="callout", brief="brief number two"),
                PlannedBlock(type="key_points", brief="brief number three"),
            ]
            await render_block_group(planned, _ctx())

        # First worker sees siblings 2 and 3; second sees 1 and 3; third sees 1 and 2.
        assert captured_siblings[0] == [
            ("callout", "brief number two"),
            ("key_points", "brief number three"),
        ]
        assert captured_siblings[1] == [
            ("text", "brief number one"),
            ("key_points", "brief number three"),
        ]
        assert captured_siblings[2] == [
            ("text", "brief number one"),
            ("callout", "brief number two"),
        ]


@pytest.mark.asyncio
async def test_fanout_semaphore_caps_concurrent_workers(mock_openai):
    """With concurrency=2, three concurrent worker calls see at most 2 in flight."""
    with patch("app.generation.workers.settings") as mock_settings:
        _configure_settings(mock_settings)
        mock_settings.GENERATION_FANOUT_CONCURRENCY = 2

        in_flight = 0
        max_in_flight = 0
        lock = asyncio.Lock()

        async def fake_parse(**_kwargs):
            nonlocal in_flight, max_in_flight
            async with lock:
                in_flight += 1
                max_in_flight = max(max_in_flight, in_flight)
            await asyncio.sleep(0)
            await asyncio.sleep(0)
            async with lock:
                in_flight -= 1
            return _make_completion(TextBlock(id="blk_tmp", order=1, content="x", style="default"))

        mock_openai.chat.completions.parse.side_effect = fake_parse

        await asyncio.gather(
            render_block(PlannedBlock(type="text", brief="brief one xx"), _ctx()),
            render_block(PlannedBlock(type="text", brief="brief two xx"), _ctx()),
            render_block(PlannedBlock(type="text", brief="brief three"), _ctx()),
        )

        assert max_in_flight <= 2
