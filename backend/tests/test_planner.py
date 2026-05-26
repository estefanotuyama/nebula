from unittest.mock import AsyncMock, MagicMock, patch

import pytest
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
    mock_settings.GEMINI_API_KEY = "test-key"
    mock_settings.GEMINI_MODEL = "gemini-2.5-flash"
    mock_settings.GEMINI_TEMPERATURE = 0.0
    mock_settings.GEMINI_MAX_OUTPUT_TOKENS = 65536
    mock_settings.GEMINI_PLANNER_THINKING_BUDGET = 4096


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
def mock_genai():
    with patch("app.learn.planner.genai") as mock:
        yield mock


@pytest.mark.asyncio
async def test_plan_study_missing_api_key():
    with patch("app.learn.planner.settings") as mock_settings:
        mock_settings.GEMINI_API_KEY = ""
        with pytest.raises(GenerationError) as exc_info:
            await plan_study([IntakeChatMessage(role="user", content="hi")], "en")
    assert "not configured" in exc_info.value.message


@pytest.mark.asyncio
async def test_plan_study_empty_transcript(mock_genai):
    with patch("app.learn.planner.settings") as mock_settings:
        _configure_settings(mock_settings)
        with pytest.raises(GenerationError) as exc_info:
            await plan_study([], "en")
    assert "empty transcript" in exc_info.value.message


@pytest.mark.asyncio
async def test_plan_study_returns_outline(mock_genai):
    with patch("app.learn.planner.settings") as mock_settings:
        _configure_settings(mock_settings)

        outline = _sample_outline()
        mock_response = MagicMock()
        mock_response.parsed = outline

        mock_generate = AsyncMock(return_value=mock_response)
        mock_genai.Client.return_value.aio.models.generate_content = mock_generate

        result = await plan_study(
            [IntakeChatMessage(role="user", content="Teach me normalization")],
            "English",
        )

        assert isinstance(result, StudyOutline)
        assert result.title == "Database Normalization"
        assert result.sections[0].color == "violet"

        call_kwargs = mock_generate.call_args.kwargs
        assert call_kwargs["model"] == "gemini-2.5-flash"
        assert call_kwargs["config"].response_schema is StudyOutline
        assert call_kwargs["config"].thinking_config.thinking_budget == 4096
        assert "curriculum designer" in call_kwargs["config"].system_instruction
        assert "English" in call_kwargs["config"].system_instruction
        contents_text = call_kwargs["contents"][0].text
        assert "[Student] Teach me normalization" in contents_text


@pytest.mark.asyncio
async def test_plan_study_passes_feedback(mock_genai):
    with patch("app.learn.planner.settings") as mock_settings:
        _configure_settings(mock_settings)

        outline = _sample_outline()
        mock_response = MagicMock()
        mock_response.parsed = outline
        mock_generate = AsyncMock(return_value=mock_response)
        mock_genai.Client.return_value.aio.models.generate_content = mock_generate

        await plan_study(
            [IntakeChatMessage(role="user", content="Teach me normalization")],
            "en",
            feedback="Make it shorter and skip BCNF",
        )

        contents_text = mock_generate.call_args.kwargs["contents"][0].text
        assert "Make it shorter and skip BCNF" in contents_text


@pytest.mark.asyncio
async def test_plan_study_wraps_api_errors(mock_genai):
    """Permanent API errors retry up to the helper's max, then surface."""
    with patch("app.learn.planner.settings") as mock_settings:
        _configure_settings(mock_settings)
        mock_generate = AsyncMock(side_effect=RuntimeError("boom"))
        mock_genai.Client.return_value.aio.models.generate_content = mock_generate

        with (
            patch("app.core.llm_retry.asyncio.sleep", new=AsyncMock()),
            pytest.raises(GenerationError) as exc_info,
        ):
            await plan_study([IntakeChatMessage(role="user", content="x")], "en")
        assert "planner API error" in exc_info.value.message
        # 1 initial + 2 retries
        assert mock_generate.call_count == 3


@pytest.mark.asyncio
async def test_plan_study_retries_transient_errors(mock_genai):
    """Transient API error followed by a successful response should still return."""
    with patch("app.learn.planner.settings") as mock_settings:
        _configure_settings(mock_settings)

        outline = _sample_outline()
        ok_response = MagicMock()
        ok_response.parsed = outline

        mock_generate = AsyncMock(side_effect=[RuntimeError("flap"), ok_response])
        mock_genai.Client.return_value.aio.models.generate_content = mock_generate

        with patch("app.core.llm_retry.asyncio.sleep", new=AsyncMock()):
            result = await plan_study(
                [IntakeChatMessage(role="user", content="Teach me normalization")],
                "en",
            )

        assert result.title == "Database Normalization"
        assert mock_generate.call_count == 2


@pytest.mark.asyncio
async def test_plan_study_fallback_parses_unparsed_response(mock_genai):
    """When parsed=None but response.text is valid JSON, fallback parse rescues."""
    with patch("app.learn.planner.settings") as mock_settings:
        _configure_settings(mock_settings)

        outline = _sample_outline()
        unparsed = MagicMock()
        unparsed.parsed = None
        unparsed.text = outline.model_dump_json()
        finish_reason = MagicMock()
        finish_reason.value = "STOP"
        unparsed.candidates = [MagicMock()]
        unparsed.candidates[0].finish_reason = finish_reason

        mock_generate = AsyncMock(return_value=unparsed)
        mock_genai.Client.return_value.aio.models.generate_content = mock_generate

        result = await plan_study(
            [IntakeChatMessage(role="user", content="Teach me normalization")],
            "en",
        )

        assert result.title == "Database Normalization"
        assert mock_generate.call_count == 1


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


def test_study_outline_rejects_estimated_block_count_above_cap():
    with pytest.raises(ValidationError):
        StudyOutline(**_outline_kwargs(estimated_block_count=50))


def test_study_outline_rejects_estimated_block_count_below_floor():
    with pytest.raises(ValidationError):
        StudyOutline(**_outline_kwargs(estimated_block_count=5))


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


def test_planned_block_accepts_non_interactive_without_widget_type():
    pb = PlannedBlock(type="text", brief="Cover the basics clearly.")
    assert pb.widget_type is None


def test_planned_block_accepts_interactive_with_widget_type():
    pb = PlannedBlock(
        type="interactive",
        brief="A slider over sample size n.",
        widget_type="slider_chart",
    )
    assert pb.widget_type == "slider_chart"


def test_planned_block_rejects_interactive_without_widget_type():
    with pytest.raises(ValidationError, match="widget_type is required"):
        PlannedBlock(type="interactive", brief="A slider over sample size n.")


def test_planned_block_rejects_widget_type_on_non_interactive():
    with pytest.raises(ValidationError, match="must be omitted"):
        PlannedBlock(
            type="text",
            brief="Cover the basics clearly.",
            widget_type="slider_chart",
        )


def test_study_outline_rejects_too_many_prerequisites():
    with pytest.raises(ValidationError):
        StudyOutline(**_outline_kwargs(prerequisites=[f"pre_{i}" for i in range(11)]))


def test_study_outline_rejects_overlong_title():
    with pytest.raises(ValidationError):
        StudyOutline(**_outline_kwargs(title="x" * 201))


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
