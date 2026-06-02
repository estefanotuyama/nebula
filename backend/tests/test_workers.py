"""Worker-level tests: schema dispatch, degradation, and fanout cap.

Tests use Pydantic AI's ``TestModel`` / ``FunctionModel`` via
``agent.override(model=...)`` instead of mocking SDK call shapes. The
agent's own grammar-constrained tool calling is exercised by Pydantic AI's
upstream tests — what we cover here is unique to the worker layer:
each block type gets the right output schema, permanent failures degrade
to a TextBlock instead of killing the section, and the fanout semaphore
caps concurrent in-flight calls.
"""

import asyncio
from unittest.mock import AsyncMock, patch

import pytest
from pydantic_ai.exceptions import (
    ContentFilterError,
    IncompleteToolCall,
    ModelHTTPError,
)
from pydantic_ai.messages import ModelMessage, ModelResponse, ToolCallPart
from pydantic_ai.models.function import AgentInfo, FunctionModel
from pydantic_ai.models.test import TestModel

import app.generation.workers as workers_mod
from app.generation.schemas import (
    CalloutBlock,
    KeyPointsBlock,
    KeyPointsItem,
    TextBlock,
)
from app.generation.workers import (
    DEGRADED_BLOCK_ID,
    SCHEMA_BY_TYPE,
    WorkerContext,
    render_block,
    render_block_group,
)
from app.learn.schemas import PlannedBlock, PlannedBlockType


@pytest.fixture(autouse=True)
def _set_api_key():
    """Worker agents need a key to build. Use a fake one — TestModel/
    FunctionModel never make real calls."""
    with (
        patch.object(workers_mod.settings, "OPENAI_API_KEY", "test-key"),
        patch.object(workers_mod.settings, "WORKER_API_KEY", ""),
        patch.object(workers_mod.settings, "WORKER_BASE_URL", None),
    ):
        yield


@pytest.fixture(autouse=True)
def _reset_state():
    """Per-test reset of the lazy model + agent cache + fanout semaphore so
    settings overrides take effect."""
    workers_mod._worker_model = None
    workers_mod._worker_agents = {}
    workers_mod._fanout_semaphore = None
    yield
    workers_mod._worker_model = None
    workers_mod._worker_agents = {}
    workers_mod._fanout_semaphore = None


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


def _override_block_type(block_type: PlannedBlockType, model):
    """Build (if needed) the agent for ``block_type`` and apply an override.

    Returns the override context manager so the test can ``with`` it.
    """
    agent = workers_mod._get_worker_agent(block_type)
    return agent.override(model=model)


def _tool_call_fn(output_obj):
    """Build a FunctionModel callable that returns one tool call with
    ``output_obj.model_dump()`` as args — the shape Pydantic AI expects from
    a strict structured-output run."""

    def fn(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        tool_name = info.output_tools[0].name
        return ModelResponse(parts=[ToolCallPart(tool_name=tool_name, args=output_obj.model_dump())])

    return fn


def test_schema_by_type_covers_every_planned_block_type():
    """Every value in ``PLANNED_BLOCK_TYPES`` must map to a Pydantic class."""
    from app.learn.schemas import PLANNED_BLOCK_TYPES

    dispatch_types = set(SCHEMA_BY_TYPE.keys())
    assert dispatch_types == PLANNED_BLOCK_TYPES, (
        f"SCHEMA_BY_TYPE is out of sync with PLANNED_BLOCK_TYPES. "
        f"Missing: {PLANNED_BLOCK_TYPES - dispatch_types}. "
        f"Extra: {dispatch_types - PLANNED_BLOCK_TYPES}."
    )


@pytest.mark.asyncio
async def test_render_block_returns_callout():
    """For a callout brief, the worker must produce a CalloutBlock."""
    callout = CalloutBlock(
        id="blk_tmp",
        order=1,
        variant="definition",
        content="A merge combines two adjacent tokens.",
    )
    with _override_block_type("callout", FunctionModel(_tool_call_fn(callout))):
        result = await render_block(
            PlannedBlock(type="callout", brief="Define 'merge'."),
            _ctx(),
        )
    assert isinstance(result, CalloutBlock)
    assert result.variant == "definition"


@pytest.mark.asyncio
async def test_render_block_returns_key_points():
    block = KeyPointsBlock(id="blk_tmp", order=1, items=[KeyPointsItem(text="one")])
    with _override_block_type("key_points", FunctionModel(_tool_call_fn(block))):
        result = await render_block(
            PlannedBlock(type="key_points", brief="Summarize three rules."),
            _ctx(),
        )
    assert isinstance(result, KeyPointsBlock)


@pytest.mark.asyncio
async def test_render_block_degrades_to_text_on_permanent_failure():
    """When retries are exhausted on transient errors, the worker returns a
    TextBlock containing the brief — the section still renders."""
    calls = {"n": 0}

    def always_fail(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        calls["n"] += 1
        raise ModelHTTPError(status_code=503, model_name="t", body="boom")

    with (
        patch.object(workers_mod.asyncio, "sleep", new=AsyncMock()),
        _override_block_type("callout", FunctionModel(always_fail)),
    ):
        result = await render_block(
            PlannedBlock(type="callout", brief="Define 'merge'."),
            _ctx(),
        )

    assert isinstance(result, TextBlock)
    assert result.content == "Define 'merge'."
    # 1 initial + 2 retries
    assert calls["n"] == 3


@pytest.mark.asyncio
async def test_render_block_degraded_marks_id_and_strips_widget_prefix():
    """A degraded block carries the sentinel id (so the orchestrator can detect
    full degradation) and strips the leaked `<type>:` brief prefix."""

    def always_fail(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        raise ModelHTTPError(status_code=503, model_name="t", body="boom")

    with (
        patch.object(workers_mod.asyncio, "sleep", new=AsyncMock()),
        _override_block_type("interactive", FunctionModel(always_fail)),
    ):
        result = await render_block(
            PlannedBlock(type="interactive", brief="interactive: walk through cost vs hit-rate"),
            _ctx(),
        )

    assert result.id == DEGRADED_BLOCK_ID
    assert result.content == "walk through cost vs hit-rate"


@pytest.mark.asyncio
async def test_render_block_degrades_on_length_cap():
    """IncompleteToolCall fails fast — retrying with the same cap won't help
    — and degrades to TextBlock."""
    calls = {"n": 0}

    def length_cap(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        calls["n"] += 1
        raise IncompleteToolCall("truncated")

    with _override_block_type("text", FunctionModel(length_cap)):
        result = await render_block(
            PlannedBlock(type="text", brief="Cover the basics."),
            _ctx(),
        )

    assert isinstance(result, TextBlock)
    assert result.content == "Cover the basics."
    assert calls["n"] == 1


@pytest.mark.asyncio
async def test_render_block_degrades_on_content_filter():
    """Safety blocks fail fast and degrade."""
    calls = {"n": 0}

    def filtered(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        calls["n"] += 1
        raise ContentFilterError("blocked")

    with _override_block_type("text", FunctionModel(filtered)):
        result = await render_block(
            PlannedBlock(type="text", brief="Cover the basics."),
            _ctx(),
        )

    assert isinstance(result, TextBlock)
    assert result.content == "Cover the basics."
    assert calls["n"] == 1


@pytest.mark.asyncio
async def test_render_block_uses_worker_base_url_when_set():
    """Setting WORKER_BASE_URL routes Pydantic AI's OpenAI provider to a
    compatible endpoint without changing call-site code."""
    with (
        patch.object(workers_mod.settings, "WORKER_BASE_URL", "https://api.deepseek.com/beta"),
        patch.object(workers_mod.settings, "WORKER_API_KEY", "test-deepseek-key"),
        patch.object(workers_mod.settings, "WORKER_MODEL", "deepseek-v4-pro"),
    ):
        # Build the model directly and inspect the provider URL — we don't
        # run a call here, just verify the wiring.
        model = workers_mod._build_worker_model()
        assert "deepseek.com" in str(model._provider.base_url)
        assert model.model_name == "deepseek-v4-pro"


@pytest.mark.asyncio
async def test_render_block_group_propagates_sibling_briefs():
    """Each worker in a group sees its peers' briefs (but not its own)."""
    captured_siblings: list[list[tuple[str, str]]] = []

    async def fake_render(plan, ctx):
        captured_siblings.append(list(ctx.sibling_briefs))
        return TextBlock(id="blk_tmp", order=1, content=plan.brief, style="default")

    with patch.object(workers_mod, "render_block", new=AsyncMock(side_effect=fake_render)):
        planned = [
            PlannedBlock(type="text", brief="brief number one"),
            PlannedBlock(type="callout", brief="brief number two"),
            PlannedBlock(type="key_points", brief="brief number three"),
        ]
        await render_block_group(planned, _ctx())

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
async def test_fanout_semaphore_caps_concurrent_workers():
    """With concurrency=2, three concurrent worker calls see at most 2 in flight."""
    in_flight = 0
    max_in_flight = 0
    lock = asyncio.Lock()

    text_out = TextBlock(id="blk_tmp", order=1, content="x", style="default")

    async def fn(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        nonlocal in_flight, max_in_flight
        async with lock:
            in_flight += 1
            max_in_flight = max(max_in_flight, in_flight)
        # Yield control twice so the asyncio.gather actually parks here and
        # the semaphore's contention is observable.
        await asyncio.sleep(0)
        await asyncio.sleep(0)
        async with lock:
            in_flight -= 1
        tool_name = info.output_tools[0].name
        return ModelResponse(parts=[ToolCallPart(tool_name=tool_name, args=text_out.model_dump())])

    with (
        patch.object(workers_mod.settings, "GENERATION_FANOUT_CONCURRENCY", 2),
        _override_block_type("text", FunctionModel(fn)),
    ):
        await asyncio.gather(
            render_block(PlannedBlock(type="text", brief="brief one xx"), _ctx()),
            render_block(PlannedBlock(type="text", brief="brief two xx"), _ctx()),
            render_block(PlannedBlock(type="text", brief="brief three"), _ctx()),
        )

    assert max_in_flight <= 2


# Silence unused import in some scenarios.
_ = TestModel
