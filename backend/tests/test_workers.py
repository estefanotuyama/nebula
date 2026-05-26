"""Worker-level tests: schema dispatch, degradation, and fanout cap.

These tests exercise the per-block worker via mocked ``genai``. Anything
that goes through ``call_with_retry`` (transient retry / fallback parse) is
already covered by ``test_planner.py``; here we focus on what's unique to
the worker layer: each block type gets the right schema, permanent failures
degrade to a TextBlock instead of killing the section, and the fanout
semaphore caps concurrent in-flight calls.
"""

import asyncio
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.generation.schemas import (
    CalloutBlock,
    KeyPointsBlock,
    KeyPointsItem,
    TextBlock,
)
from app.generation.workers import SCHEMA_BY_TYPE, WorkerContext, render_block, render_block_group
from app.learn.schemas import PlannedBlock


def _configure_settings(mock_settings):
    mock_settings.GEMINI_API_KEY = "test-key"
    mock_settings.GEMINI_MODEL = "gemini-2.5-flash"
    mock_settings.GEMINI_TEMPERATURE = 0.0
    mock_settings.GEMINI_WORKER_MAX_OUTPUT_TOKENS = 1500
    mock_settings.GENERATION_FANOUT_CONCURRENCY = 4


@pytest.fixture
def mock_genai():
    with patch("app.generation.workers.genai") as mock:
        yield mock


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

    The validator-enforced ``frozenset`` is the canonical source after the
    Literal demotion (see schemas.py). Adding a new block type requires both
    a ``PLANNED_BLOCK_TYPES`` entry AND a ``SCHEMA_BY_TYPE`` entry.
    """
    from app.learn.schemas import PLANNED_BLOCK_TYPES

    dispatch_types = set(SCHEMA_BY_TYPE.keys())
    assert dispatch_types == PLANNED_BLOCK_TYPES, (
        f"SCHEMA_BY_TYPE is out of sync with PLANNED_BLOCK_TYPES. "
        f"Missing: {PLANNED_BLOCK_TYPES - dispatch_types}. "
        f"Extra: {dispatch_types - PLANNED_BLOCK_TYPES}."
    )


@pytest.mark.asyncio
async def test_render_block_dispatches_callout_schema(mock_genai):
    """For a callout brief, the worker config must use CalloutBlock as the schema."""
    with patch("app.generation.workers.settings") as mock_settings:
        _configure_settings(mock_settings)

        callout = CalloutBlock(
            id="blk_tmp", order=1, variant="definition", content="A merge combines two adjacent tokens."
        )
        mock_response = MagicMock()
        mock_response.parsed = callout
        mock_generate = AsyncMock(return_value=mock_response)
        mock_genai.Client.return_value.aio.models.generate_content = mock_generate

        result = await render_block(
            PlannedBlock(type="callout", brief="Define 'merge'."),
            _ctx(),
        )

    assert isinstance(result, CalloutBlock)
    config = mock_generate.call_args.kwargs["config"]
    assert config.response_schema is CalloutBlock
    # Workers run with thinking disabled — planner did the deliberation.
    assert config.thinking_config.thinking_budget == 0
    assert config.max_output_tokens == 1500


@pytest.mark.asyncio
async def test_render_block_dispatches_key_points_schema(mock_genai):
    with patch("app.generation.workers.settings") as mock_settings:
        _configure_settings(mock_settings)

        block = KeyPointsBlock(id="blk_tmp", order=1, items=[KeyPointsItem(text="one")])
        mock_response = MagicMock()
        mock_response.parsed = block
        mock_genai.Client.return_value.aio.models.generate_content = AsyncMock(return_value=mock_response)

        result = await render_block(
            PlannedBlock(type="key_points", brief="Summarize three rules."),
            _ctx(),
        )

    assert isinstance(result, KeyPointsBlock)


@pytest.mark.asyncio
async def test_render_block_degrades_to_text_on_permanent_failure(mock_genai):
    """When call_with_retry exhausts its retries, the worker returns a TextBlock
    containing the brief — the section still renders."""
    with patch("app.generation.workers.settings") as mock_settings:
        _configure_settings(mock_settings)

        # Persistent API error → all retries fail.
        mock_genai.Client.return_value.aio.models.generate_content = AsyncMock(
            side_effect=RuntimeError("boom")
        )

        with patch("app.core.llm_retry.asyncio.sleep", new=AsyncMock()):
            result = await render_block(
                PlannedBlock(type="callout", brief="Define 'merge'."),
                _ctx(),
            )

    assert isinstance(result, TextBlock)
    assert result.content == "Define 'merge'."


@pytest.mark.asyncio
async def test_render_block_degrades_on_safety_block(mock_genai):
    """Safety blocks come back as parsed=None with finish_reason=SAFETY. Per
    design, the worker still degrades — one bad block doesn't kill the study."""
    with patch("app.generation.workers.settings") as mock_settings:
        _configure_settings(mock_settings)

        response = MagicMock()
        response.parsed = None
        response.text = None
        finish_reason = MagicMock()
        finish_reason.value = "SAFETY"
        response.candidates = [MagicMock()]
        response.candidates[0].finish_reason = finish_reason

        mock_genai.Client.return_value.aio.models.generate_content = AsyncMock(return_value=response)

        result = await render_block(
            PlannedBlock(type="text", brief="Cover the basics."),
            _ctx(),
        )

    assert isinstance(result, TextBlock)
    assert result.content == "Cover the basics."


@pytest.mark.asyncio
async def test_render_block_group_propagates_sibling_briefs(mock_genai):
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
async def test_fanout_semaphore_caps_concurrent_workers(mock_genai):
    """With concurrency=2, three concurrent worker calls see at most 2 in flight."""
    with patch("app.generation.workers.settings") as mock_settings:
        _configure_settings(mock_settings)
        mock_settings.GENERATION_FANOUT_CONCURRENCY = 2

        in_flight = 0
        max_in_flight = 0
        lock = asyncio.Lock()

        async def fake_generate(**_kwargs):
            nonlocal in_flight, max_in_flight
            async with lock:
                in_flight += 1
                max_in_flight = max(max_in_flight, in_flight)
            await asyncio.sleep(0)
            await asyncio.sleep(0)
            async with lock:
                in_flight -= 1
            response = MagicMock()
            response.parsed = TextBlock(id="blk_tmp", order=1, content="x", style="default")
            return response

        mock_genai.Client.return_value.aio.models.generate_content = AsyncMock(side_effect=fake_generate)

        await asyncio.gather(
            render_block(PlannedBlock(type="text", brief="brief one xx"), _ctx()),
            render_block(PlannedBlock(type="text", brief="brief two xx"), _ctx()),
            render_block(PlannedBlock(type="text", brief="brief three"), _ctx()),
        )

        assert max_in_flight <= 2
