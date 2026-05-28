from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from openai import ContentFilterFinishReasonError, LengthFinishReasonError, OpenAIError
from pydantic import ValidationError

from app.core.exceptions import GenerationError
from app.learn.planner import plan_study
from app.learn.schemas import (
    IntakeChatMessage,
    OutlineSection,
    PlannedBlock,
    StudyOutline,
)


def _configure_settings(mock_settings):
    mock_settings.OPENAI_API_KEY = "test-key"
    mock_settings.PLANNER_MODEL = "gpt-4.1-mini"
    mock_settings.PLANNER_TEMPERATURE = 0.0
    mock_settings.PLANNER_MAX_TOKENS = 8192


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


def _make_completion(*, parsed: StudyOutline | None, refusal: str | None = None) -> MagicMock:
    """Build a minimal mock of an OpenAI ChatCompletion shaped like what
    ``client.chat.completions.parse`` returns."""
    completion = MagicMock()
    completion.choices = [MagicMock()]
    completion.choices[0].message.parsed = parsed
    completion.choices[0].message.refusal = refusal
    completion.usage.prompt_tokens = 100
    completion.usage.completion_tokens = 500
    completion.usage.total_tokens = 600
    return completion


@pytest.fixture
def mock_openai():
    """Patch the AsyncOpenAI class so ``AsyncOpenAI(...)`` returns a mock client
    with an AsyncMock ``chat.completions.parse``."""
    with patch("app.learn.planner.AsyncOpenAI") as mock_cls:
        client = MagicMock()
        client.chat.completions.parse = AsyncMock()
        mock_cls.return_value = client
        yield client


@pytest.mark.asyncio
async def test_plan_study_missing_api_key():
    with patch("app.learn.planner.settings") as mock_settings:
        mock_settings.OPENAI_API_KEY = ""
        with pytest.raises(GenerationError) as exc_info:
            await plan_study([IntakeChatMessage(role="user", content="hi")], "en")
    assert "not configured" in exc_info.value.message


@pytest.mark.asyncio
async def test_plan_study_empty_transcript(mock_openai):
    with patch("app.learn.planner.settings") as mock_settings:
        _configure_settings(mock_settings)
        with pytest.raises(GenerationError) as exc_info:
            await plan_study([], "en")
    assert "empty transcript" in exc_info.value.message


@pytest.mark.asyncio
async def test_plan_study_returns_outline(mock_openai):
    with patch("app.learn.planner.settings") as mock_settings:
        _configure_settings(mock_settings)

        outline = _sample_outline()
        mock_openai.chat.completions.parse.return_value = _make_completion(parsed=outline)

        result = await plan_study(
            [IntakeChatMessage(role="user", content="Teach me normalization")],
            "English",
        )

        assert isinstance(result, StudyOutline)
        assert result.title == "Database Normalization"
        assert result.sections[0].color == "violet"

        call_kwargs = mock_openai.chat.completions.parse.call_args.kwargs
        assert call_kwargs["model"] == "gpt-4.1-mini"
        assert call_kwargs["response_format"] is StudyOutline
        assert call_kwargs["temperature"] == 0.0
        assert call_kwargs["max_tokens"] == 8192

        messages = call_kwargs["messages"]
        assert messages[0]["role"] == "system"
        assert "curriculum designer" in messages[0]["content"]
        assert "English" in messages[0]["content"]
        assert messages[1]["role"] == "user"
        assert "[Student] Teach me normalization" in messages[1]["content"]


@pytest.mark.asyncio
async def test_plan_study_passes_feedback(mock_openai):
    with patch("app.learn.planner.settings") as mock_settings:
        _configure_settings(mock_settings)

        outline = _sample_outline()
        mock_openai.chat.completions.parse.return_value = _make_completion(parsed=outline)

        await plan_study(
            [IntakeChatMessage(role="user", content="Teach me normalization")],
            "en",
            feedback="Make it shorter and skip BCNF",
        )

        messages = mock_openai.chat.completions.parse.call_args.kwargs["messages"]
        assert "Make it shorter and skip BCNF" in messages[1]["content"]


@pytest.mark.asyncio
async def test_plan_study_wraps_api_errors(mock_openai):
    """Permanent API errors retry up to the helper's max, then surface."""
    with patch("app.learn.planner.settings") as mock_settings:
        _configure_settings(mock_settings)
        mock_openai.chat.completions.parse.side_effect = OpenAIError("boom")

        with (
            patch("app.learn.planner.asyncio.sleep", new=AsyncMock()),
            pytest.raises(GenerationError) as exc_info,
        ):
            await plan_study([IntakeChatMessage(role="user", content="x")], "en")
        assert "planner API error" in exc_info.value.message
        # 1 initial + 2 retries
        assert mock_openai.chat.completions.parse.call_count == 3


@pytest.mark.asyncio
async def test_plan_study_retries_transient_errors(mock_openai):
    """Transient API error followed by a successful response should still return."""
    with patch("app.learn.planner.settings") as mock_settings:
        _configure_settings(mock_settings)

        outline = _sample_outline()
        ok = _make_completion(parsed=outline)

        mock_openai.chat.completions.parse.side_effect = [OpenAIError("flap"), ok]

        with patch("app.learn.planner.asyncio.sleep", new=AsyncMock()):
            result = await plan_study(
                [IntakeChatMessage(role="user", content="Teach me normalization")],
                "en",
            )

        assert result.title == "Database Normalization"
        assert mock_openai.chat.completions.parse.call_count == 2


@pytest.mark.asyncio
async def test_plan_study_propagates_non_openai_exceptions(mock_openai):
    """Programming bugs (AttributeError, etc.) must propagate immediately,
    not get retried three times. The narrowed ``except OpenAIError`` makes
    this guarantee explicit; pin it with a test."""
    with patch("app.learn.planner.settings") as mock_settings:
        _configure_settings(mock_settings)
        mock_openai.chat.completions.parse.side_effect = AttributeError("typo somewhere")

        with pytest.raises(AttributeError):
            await plan_study([IntakeChatMessage(role="user", content="x")], "en")

        assert mock_openai.chat.completions.parse.call_count == 1


@pytest.mark.asyncio
async def test_plan_study_surfaces_refusal(mock_openai):
    """If the model refuses (message.refusal set), fail loud — no retry."""
    with patch("app.learn.planner.settings") as mock_settings:
        _configure_settings(mock_settings)
        mock_openai.chat.completions.parse.return_value = _make_completion(
            parsed=None, refusal="I cannot help with that."
        )

        with pytest.raises(GenerationError) as exc_info:
            await plan_study([IntakeChatMessage(role="user", content="x")], "en")

        assert "refused" in exc_info.value.message
        # One call, no retries — refusals are sticky.
        assert mock_openai.chat.completions.parse.call_count == 1


@pytest.mark.asyncio
async def test_plan_study_fails_loud_on_max_tokens(mock_openai):
    """LengthFinishReasonError = output exceeded max_tokens. Retrying with
    the same cap won't change anything — fail immediately so the operator
    knows to raise the limit."""
    with patch("app.learn.planner.settings") as mock_settings:
        _configure_settings(mock_settings)
        mock_openai.chat.completions.parse.side_effect = LengthFinishReasonError(completion=MagicMock())

        with pytest.raises(GenerationError) as exc_info:
            await plan_study([IntakeChatMessage(role="user", content="x")], "en")

        assert "max_tokens" in exc_info.value.message
        assert mock_openai.chat.completions.parse.call_count == 1


@pytest.mark.asyncio
async def test_plan_study_fails_loud_on_content_filter(mock_openai):
    """ContentFilterFinishReasonError = safety system blocked the output.
    Retrying won't change the verdict — fail immediately."""
    with patch("app.learn.planner.settings") as mock_settings:
        _configure_settings(mock_settings)
        mock_openai.chat.completions.parse.side_effect = ContentFilterFinishReasonError()

        with pytest.raises(GenerationError) as exc_info:
            await plan_study([IntakeChatMessage(role="user", content="x")], "en")

        assert "content filters" in exc_info.value.message
        assert mock_openai.chat.completions.parse.call_count == 1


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
    """``type`` is a Literal enum, so Pydantic rejects unknown values at field
    validation. This is also what OpenAI's grammar-decoder enforces at emit
    time — bad values can't be emitted, but the Pydantic check covers any
    code path that bypasses the LLM (test fixtures, persisted legacy data)."""
    with pytest.raises(ValidationError):
        PlannedBlock(type="not_a_real_type", brief="something or other")


def test_planned_block_folds_legacy_widget_type_into_brief():
    """Backcompat: outlines stored before widget_type was removed have it as
    a sibling field. The before-validator must fold it into the brief prefix
    so the worker still picks the right widget on retry."""
    pb = PlannedBlock.model_validate(
        {
            "type": "interactive",
            "brief": "Walk through cost vs cache-hit-rate at p99.",
            "widget_type": "slider_chart",
        }
    )
    assert pb.brief == "slider_chart: Walk through cost vs cache-hit-rate at p99."


def test_planned_block_legacy_fold_skips_when_brief_already_prefixed():
    """Don't double-prefix if the saved brief already starts with a widget."""
    pb = PlannedBlock.model_validate(
        {
            "type": "interactive",
            "brief": "slider_chart: walk through the tradeoff.",
            "widget_type": "slider_chart",
        }
    )
    assert pb.brief == "slider_chart: walk through the tradeoff."


def test_planned_block_legacy_fold_ignores_unknown_widget():
    """A garbage widget_type from corrupted legacy data shouldn't pollute the
    brief — drop it silently. The brief stays as-is."""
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
