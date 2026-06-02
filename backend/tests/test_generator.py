"""Slides-path generator tests.

The slides generator wraps a Pydantic AI ``Agent`` with multimodal input
(text + slide images) and ``output_type=StudyContent``. These tests cover
what's specific to the wrapper: API-key gating, error classification, and
returning the parsed StudyContent.
"""

from __future__ import annotations

from unittest.mock import patch

import pytest
from pydantic_ai.exceptions import IncompleteToolCall, ModelHTTPError
from pydantic_ai.messages import ModelMessage, ModelResponse, ToolCallPart
from pydantic_ai.models.function import AgentInfo, FunctionModel

import app.generation.generator as gen_mod
from app.core.exceptions import GenerationError
from app.generation.generator import generate_study_content
from app.generation.parser import ImageRef, ParsedSlide, ParsedSlides
from app.generation.schemas import HeadingBlock, StudyContent, TextBlock


def _make_parsed_slides(
    text: str = "Slide 1 content",
    notes: str | None = None,
    images: list[ImageRef] | None = None,
) -> ParsedSlides:
    return ParsedSlides(
        slides=[
            ParsedSlide(number=1, text=text, notes=notes, images=images or []),
        ],
        total_slides=1,
    )


def _tool_call_fn(output_obj):
    def fn(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        tool_name = info.output_tools[0].name
        return ModelResponse(parts=[ToolCallPart(tool_name=tool_name, args=output_obj.model_dump())])

    return fn


@pytest.fixture
def _gemini_key():
    with patch.object(gen_mod.settings, "GEMINI_API_KEY", "test-key"):
        yield


@pytest.mark.asyncio
async def test_generate_study_content_missing_api_key():
    with patch.object(gen_mod.settings, "GEMINI_API_KEY", ""):
        parsed = _make_parsed_slides()
        with pytest.raises(GenerationError, match="not configured"):
            await generate_study_content(parsed, "en")


@pytest.mark.asyncio
async def test_generate_study_content_success(_gemini_key):
    expected = StudyContent(
        title="Introduction to Python",
        summary="An overview of Python programming.",
        blocks=[
            HeadingBlock(
                id="blk_01",
                source_slides=[1],
                order=1,
                level="1",
                text="Python Overview",
            ),
            TextBlock(
                id="blk_02",
                source_slides=[1],
                order=2,
                content="Python is a high-level programming language.",
            ),
        ],
    )

    agent = gen_mod._build_agent("en")
    with (
        agent.override(model=FunctionModel(_tool_call_fn(expected))),
        patch.object(gen_mod, "_build_agent", return_value=agent),
    ):
        result = await generate_study_content(_make_parsed_slides(text="What is Python?"), "en")

    assert result.title == "Introduction to Python"
    assert len(result.blocks) == 2


@pytest.mark.asyncio
async def test_generate_study_content_api_error(_gemini_key):
    def boom(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        raise ModelHTTPError(status_code=429, model_name="t", body="rate limited")

    agent = gen_mod._build_agent("en")
    with (
        agent.override(model=FunctionModel(boom)),
        patch.object(gen_mod, "_build_agent", return_value=agent),
        pytest.raises(GenerationError, match="Gemini API error"),
    ):
        await generate_study_content(_make_parsed_slides(text="Test"), "en")


@pytest.mark.asyncio
async def test_generate_study_content_timeout_fails_loud(_gemini_key):
    """A request timeout raises httpx.TimeoutException (not a ModelAPIError),
    so it must be caught explicitly — otherwise the detached pipeline hangs
    forever with no error and the UI spins."""
    import httpx

    def stall(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        raise httpx.ReadTimeout("timed out")

    agent = gen_mod._build_agent("en")
    with (
        agent.override(model=FunctionModel(stall)),
        patch.object(gen_mod, "_build_agent", return_value=agent),
        pytest.raises(GenerationError, match="timeout"),
    ):
        await generate_study_content(_make_parsed_slides(), "en")


@pytest.mark.asyncio
async def test_generate_study_content_length_cap_fails_loud(_gemini_key):
    """IncompleteToolCall = the model truncated mid-response. Surface a
    user-friendly message explaining the topic may be too broad."""

    def trunc(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        raise IncompleteToolCall("truncated")

    agent = gen_mod._build_agent("en")
    with (
        agent.override(model=FunctionModel(trunc)),
        patch.object(gen_mod, "_build_agent", return_value=agent),
        pytest.raises(GenerationError, match="token limit"),
    ):
        await generate_study_content(_make_parsed_slides(), "en")


@pytest.mark.asyncio
async def test_generate_study_content_with_images(_gemini_key):
    """Image inputs are accepted alongside text — the agent still returns
    a parsed StudyContent without error."""
    expected = StudyContent(
        title="Test",
        summary="Test summary",
        blocks=[
            HeadingBlock(id="blk_01", source_slides=[1], order=1, level="1", text="Test"),
        ],
    )
    image_data = b"\x89PNG\r\n\x1a\n" + b"\x00" * 10
    parsed = ParsedSlides(
        slides=[
            ParsedSlide(
                number=1,
                text="Test slide",
                notes="Speaker notes",
                images=[
                    ImageRef(
                        data=image_data,
                        mime_type="image/png",
                        slide_number=1,
                        image_index=1,
                    )
                ],
            )
        ],
        total_slides=1,
    )

    agent = gen_mod._build_agent("en")
    with (
        agent.override(model=FunctionModel(_tool_call_fn(expected))),
        patch.object(gen_mod, "_build_agent", return_value=agent),
    ):
        result = await generate_study_content(parsed, "en")

    assert result.title == "Test"


def test_build_prompt_labels_images_with_slide_and_index():
    """Each image must be preceded by an [Image slide_number=N image_index=M]
    label carrying the parser's exact indices, so an image_ref block can copy
    them and the pipeline join (slide_number, image_index) -> URL resolves."""
    from pydantic_ai import BinaryContent

    parsed = ParsedSlides(
        slides=[
            ParsedSlide(
                number=3,
                text="Slide text",
                notes=None,
                images=[
                    ImageRef(data=b"x", mime_type="image/png", slide_number=3, image_index=2),
                ],
            )
        ],
        total_slides=1,
    )

    parts = gen_mod._build_prompt(parsed)

    label_idx = parts.index("[Image slide_number=3 image_index=2]")
    # The label must immediately precede its binary image.
    assert isinstance(parts[label_idx + 1], BinaryContent)


def test_format_system_prompt_language():
    from app.generation.prompts import format_system_prompt

    result = format_system_prompt("Portuguese")
    assert "Portuguese" in result
    assert "{language}" not in result
    assert '"level": "1" | "2" | "3"' in result


def test_format_system_prompt_intro_pattern():
    from app.generation.prompts import format_system_prompt

    result = format_system_prompt("English")
    assert "A **lead text** block that directly frames the topic" in result
    assert "A compact **key_points** block" in result
    assert 'Do NOT default to "Imagine..." openings' in result
