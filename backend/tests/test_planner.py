from unittest.mock import patch

import pytest
from pydantic import ValidationError
from pydantic_ai.exceptions import (
    ContentFilterError,
    IncompleteToolCall,
    ModelHTTPError,
)
from pydantic_ai.messages import ModelMessage, ModelResponse, TextPart, ToolCallPart
from pydantic_ai.models.function import AgentInfo, FunctionModel
from pydantic_ai.models.test import TestModel

import app.learn.planner as planner_mod
from app.core.exceptions import GenerationError
from app.learn.planner import plan_study
from app.learn.schemas import (
    IntakeChatMessage,
    OutlineSection,
    PlannedBlock,
    StudyOutline,
)


def _sample_outline() -> StudyOutline:
    return StudyOutline(
        title="Database Normalization",
        scope_summary="Covers 1NF, 2NF, 3NF.",
        core_insight="Every fact lives in exactly one place.",
        prerequisites=["SQL basics"],
        preamble_blocks=[
            PlannedBlock(
                type="text",
                brief="Lead: define normalization and motivate why it matters before any formalism.",
            ),
            PlannedBlock(
                type="key_points",
                brief="Overview the three normal forms covered by this study.",
            ),
        ],
        sections=[
            OutlineSection(
                heading="Why normalize",
                color="violet",
                learning_goal="Explain update anomalies.",
                concepts=["redundancy", "anomalies"],
                blocks=[
                    PlannedBlock(
                        type="text",
                        brief="Explain redundancy with a concrete duplicated-row example.",
                    ),
                    PlannedBlock(
                        type="comparison",
                        brief="Contrast denormalized vs normalized schemas on update behavior.",
                    ),
                    PlannedBlock(
                        type="key_points",
                        brief="Summarize the three anomalies redundancy causes.",
                    ),
                ],
            )
        ],
        estimated_block_count=18,
    )


@pytest.fixture
def planner_agent():
    """Force the lazy module-level agent to build with a fake API key and
    expose it for ``agent.override(model=...)``. Clears the cache after
    the test so each test gets a fresh agent."""
    with patch.object(planner_mod.settings, "OPENAI_API_KEY", "test-key"):
        planner_mod._agent = None
        agent = planner_mod._get_agent()
        try:
            yield agent
        finally:
            planner_mod._agent = None


@pytest.mark.asyncio
async def test_plan_study_missing_api_key():
    """The lazy ``_get_agent()`` raises GenerationError when no key is set."""
    with patch.object(planner_mod.settings, "OPENAI_API_KEY", ""):
        planner_mod._agent = None
        with pytest.raises(GenerationError, match="not configured"):
            await plan_study([IntakeChatMessage(role="user", content="hi")], "en")


@pytest.mark.asyncio
async def test_plan_study_empty_transcript(planner_agent):
    with pytest.raises(GenerationError, match="empty transcript"):
        await plan_study([], "en")


@pytest.mark.asyncio
async def test_plan_study_returns_outline(planner_agent):
    """TestModel with a configured outline drives the agent to return it
    directly — no provider call, deterministic."""
    outline = _sample_outline()
    with planner_agent.override(model=TestModel(custom_output_args=outline.model_dump())):
        result = await plan_study(
            [IntakeChatMessage(role="user", content="Teach me normalization")],
            "English",
        )
    assert isinstance(result, StudyOutline)
    assert result.title == "Database Normalization"
    assert result.sections[0].color == "violet"


@pytest.mark.asyncio
async def test_plan_study_retries_transient_errors(planner_agent):
    """Transient API error followed by a successful response should still return."""
    outline = _sample_outline()
    calls = {"n": 0}

    def flap_then_ok(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        calls["n"] += 1
        if calls["n"] == 1:
            raise ModelHTTPError(status_code=503, model_name="t", body="flap")
        tool_name = info.output_tools[0].name
        return ModelResponse(parts=[ToolCallPart(tool_name=tool_name, args=outline.model_dump())])

    with (
        patch("app.learn.planner.asyncio.sleep", new_callable=_async_noop()),
        planner_agent.override(model=FunctionModel(flap_then_ok)),
    ):
        result = await plan_study(
            [IntakeChatMessage(role="user", content="Teach me normalization")],
            "en",
        )
    assert result.title == "Database Normalization"
    assert calls["n"] == 2


@pytest.mark.asyncio
async def test_plan_study_wraps_api_errors(planner_agent):
    """Permanent API errors retry up to the helper's max, then surface."""
    calls = {"n": 0}

    def always_fail(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        calls["n"] += 1
        raise ModelHTTPError(status_code=503, model_name="t", body="boom")

    with (
        patch("app.learn.planner.asyncio.sleep", new_callable=_async_noop()),
        planner_agent.override(model=FunctionModel(always_fail)),
        pytest.raises(GenerationError, match="failed after"),
    ):
        await plan_study([IntakeChatMessage(role="user", content="x")], "en")
    # 1 initial + 2 retries
    assert calls["n"] == 3


@pytest.mark.asyncio
async def test_plan_study_fails_loud_on_length_cap(planner_agent):
    """IncompleteToolCall = output exceeded max_tokens. Retrying with the
    same cap won't change anything — fail immediately."""
    calls = {"n": 0}

    def length_cap(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        calls["n"] += 1
        raise IncompleteToolCall("output truncated")

    with (
        planner_agent.override(model=FunctionModel(length_cap)),
        pytest.raises(GenerationError, match="max_tokens"),
    ):
        await plan_study([IntakeChatMessage(role="user", content="x")], "en")
    assert calls["n"] == 1


@pytest.mark.asyncio
async def test_plan_study_fails_loud_on_content_filter(planner_agent):
    """ContentFilterError = safety system blocked the output. Retrying
    won't change the verdict — fail immediately."""
    calls = {"n": 0}

    def filtered(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        calls["n"] += 1
        raise ContentFilterError("blocked")

    with (
        planner_agent.override(model=FunctionModel(filtered)),
        pytest.raises(GenerationError, match="content filters"),
    ):
        await plan_study([IntakeChatMessage(role="user", content="x")], "en")
    assert calls["n"] == 1


@pytest.mark.asyncio
async def test_plan_study_propagates_programming_bugs(planner_agent):
    """Programming bugs (AttributeError, etc.) must propagate immediately,
    not get retried three times."""
    calls = {"n": 0}

    def boom(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        calls["n"] += 1
        raise AttributeError("typo somewhere")

    with (
        patch("app.learn.planner.asyncio.sleep", new_callable=_async_noop()),
        planner_agent.override(model=FunctionModel(boom)),
        pytest.raises(AttributeError),
    ):
        await plan_study([IntakeChatMessage(role="user", content="x")], "en")
    assert calls["n"] == 1


# --- pure schema tests (no LLM call) ---


def _planned_block(
    block_type: str = "text",
    brief: str = "Cover the load-bearing concept clearly.",
) -> PlannedBlock:
    return PlannedBlock(type=block_type, brief=brief)


def _section_kwargs(**overrides):
    base = {
        "heading": "Why normalize",
        "color": "violet",
        "learning_goal": "Explain update anomalies.",
        "concepts": ["redundancy", "anomalies"],
        "blocks": [_planned_block("text"), _planned_block("comparison")],
    }
    base.update(overrides)
    return base


def _outline_kwargs(**overrides):
    base = {
        "title": "Database Normalization",
        "scope_summary": "Covers 1NF, 2NF, 3NF.",
        "core_insight": "Every fact lives in exactly one place.",
        "prerequisites": ["SQL basics"],
        "preamble_blocks": [_planned_block("text", "Lead: introduce normalization.")],
        "sections": [OutlineSection(**_section_kwargs())],
        "estimated_block_count": 18,
    }
    base.update(overrides)
    return base


def test_study_outline_rejects_more_than_eight_sections():
    sections = [OutlineSection(**_section_kwargs()) for _ in range(9)]
    with pytest.raises(ValidationError):
        StudyOutline(**_outline_kwargs(sections=sections))


def test_outline_section_rejects_more_than_ten_concepts():
    section_kwargs = _section_kwargs(concepts=[f"concept_{i}" for i in range(11)])
    with pytest.raises(ValidationError):
        OutlineSection(**section_kwargs)


def test_outline_section_rejects_more_than_eight_planned_blocks():
    section_kwargs = _section_kwargs(blocks=[_planned_block("text") for _ in range(9)])
    with pytest.raises(ValidationError):
        OutlineSection(**section_kwargs)


def test_study_outline_rejects_more_than_four_preamble_blocks():
    with pytest.raises(ValidationError):
        StudyOutline(**_outline_kwargs(preamble_blocks=[_planned_block("text") for _ in range(5)]))


def test_planned_block_accepts_known_type():
    pb = PlannedBlock(type="text", brief="Cover the basics clearly.")
    assert pb.type == "text"


def test_planned_block_accepts_interactive_with_widget_in_brief():
    """Interactive blocks encode widget_type in the brief prefix, not a field."""
    pb = PlannedBlock(
        type="interactive",
        brief="slider_chart: walk through cost vs cache-hit-rate at p99.",
    )
    assert pb.type == "interactive"


def test_planned_block_rejects_unknown_type():
    with pytest.raises(ValidationError):
        PlannedBlock(type="not_a_real_type", brief="something or other")


def test_planned_block_folds_legacy_widget_type_into_brief():
    pb = PlannedBlock.model_validate(
        {
            "type": "interactive",
            "brief": "Walk through cost vs cache-hit-rate at p99.",
            "widget_type": "slider_chart",
        }
    )
    assert pb.brief == "slider_chart: Walk through cost vs cache-hit-rate at p99."


def test_planned_block_legacy_fold_skips_when_brief_already_prefixed():
    pb = PlannedBlock.model_validate(
        {
            "type": "interactive",
            "brief": "slider_chart: walk through the tradeoff.",
            "widget_type": "slider_chart",
        }
    )
    assert pb.brief == "slider_chart: walk through the tradeoff."


def test_planned_block_legacy_fold_ignores_unknown_widget():
    pb = PlannedBlock.model_validate(
        {
            "type": "interactive",
            "brief": "Walk through the tradeoff.",
            "widget_type": "not_a_widget",
        }
    )
    assert pb.brief == "Walk through the tradeoff."


def test_study_outline_rejects_too_many_prerequisites():
    with pytest.raises(ValidationError):
        StudyOutline(**_outline_kwargs(prerequisites=[f"pre_{i}" for i in range(11)]))


@pytest.mark.asyncio
async def test_plan_endpoint(client):
    outline = _sample_outline()

    async def _fake_plan(*_args, **_kwargs):
        return outline

    with patch("app.learn.router.plan_study", _fake_plan):
        response = await client.post(
            "/learn/plan",
            json={
                "transcript": [{"role": "user", "content": "Teach me normalization"}],
                "language": "en",
            },
        )

    assert response.status_code == 200
    body = response.json()
    assert body["title"] == "Database Normalization"
    assert body["sections"][0]["color"] == "violet"


# --- helpers ---


def _async_noop():
    """Return a factory that creates a fresh AsyncMock that resolves immediately.
    Used to skip exponential backoff in retry tests."""
    from unittest.mock import AsyncMock

    return lambda: AsyncMock()


# Silence unused-import warning for TextPart (kept for future tool-result tests).
_ = TextPart
