from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.core.exceptions import GenerationError
from app.generation.generator import (
    generate_study_content,
    generate_study_content_stream_from_topic,
)
from app.generation.parser import ImageRef, ParsedSlide, ParsedSlides
from app.generation.schemas import (
    HeadingBlock,
    StudyContent,
    TextBlock,
)


def _make_parsed_slides(
    text: str = "Slide 1 content",
    notes: str | None = None,
    images: list[ImageRef] | None = None,
) -> ParsedSlides:
    return ParsedSlides(
        slides=[
            ParsedSlide(
                number=1,
                text=text,
                notes=notes,
                images=images or [],
            )
        ],
        total_slides=1,
    )


@pytest.fixture
def mock_genai():
    with patch("app.generation.generator.genai") as mock:
        yield mock


def _setup_mock_response(mock_genai, parsed_value):
    mock_response = MagicMock()
    mock_response.parsed = parsed_value
    mock_genai.Client.return_value.models.generate_content.return_value = mock_response
    return mock_response


def _configure_mock_settings(mock_settings):
    mock_settings.GEMINI_API_KEY = "test-key"
    mock_settings.GEMINI_MODEL = "gemini-2.5-flash"
    mock_settings.GEMINI_TEMPERATURE = 0.0
    mock_settings.GEMINI_MAX_OUTPUT_TOKENS = 65536
    mock_settings.GEMINI_THINKING_BUDGET = 1024


def test_generate_study_content_missing_api_key(mock_genai):
    with patch("app.generation.generator.settings") as mock_settings:
        mock_settings.GEMINI_API_KEY = ""
        mock_settings.GEMINI_MODEL = "gemini-2.5-flash"
        mock_settings.GEMINI_TEMPERATURE = 0.0
        mock_settings.GEMINI_MAX_OUTPUT_TOKENS = 65536
        mock_settings.GEMINI_THINKING_BUDGET = 1024

        parsed = _make_parsed_slides()

        with pytest.raises(GenerationError) as exc_info:
            generate_study_content(parsed, "en")

        assert "not configured" in exc_info.value.message


def test_generate_study_content_success(mock_genai):
    with patch("app.generation.generator.settings") as mock_settings:
        _configure_mock_settings(mock_settings)

        parsed = _make_parsed_slides(text="What is Python?")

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
        _setup_mock_response(mock_genai, expected)

        result = generate_study_content(parsed, "en")

        assert result.title == "Introduction to Python"
        assert result.summary == "An overview of Python programming."
        assert len(result.blocks) == 2
        assert result.blocks[0].id == "blk_01"
        assert result.blocks[1].id == "blk_02"


def test_generate_study_content_api_error(mock_genai):
    with patch("app.generation.generator.settings") as mock_settings:
        _configure_mock_settings(mock_settings)

        parsed = _make_parsed_slides(text="Test")

        mock_genai.Client.return_value.models.generate_content.side_effect = (
            RuntimeError("Rate limit exceeded")
        )

        with pytest.raises(GenerationError) as exc_info:
            generate_study_content(parsed, "en")

        assert "Gemini API error" in exc_info.value.message


def test_generate_study_content_empty_response(mock_genai):
    with patch("app.generation.generator.settings") as mock_settings:
        _configure_mock_settings(mock_settings)

        parsed = _make_parsed_slides(text="Test")

        _setup_mock_response(mock_genai, None)

        with pytest.raises(GenerationError) as exc_info:
            generate_study_content(parsed, "en")

        assert "Empty response" in exc_info.value.message


def test_generate_study_content_with_images(mock_genai):
    with patch("app.generation.generator.settings") as mock_settings:
        _configure_mock_settings(mock_settings)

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

        expected = StudyContent(
            title="Test",
            summary="Test summary",
            blocks=[
                HeadingBlock(
                    id="blk_01",
                    source_slides=[1],
                    order=1,
                    level="1",
                    text="Test",
                )
            ],
        )
        _setup_mock_response(mock_genai, expected)

        result = generate_study_content(parsed, "en")

        assert result.title == "Test"
        mock_genai.Client.return_value.models.generate_content.assert_called_once()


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


@pytest.mark.asyncio
async def test_generate_study_content_stream_from_topic_uses_topic_prompt(
    mock_genai,
):
    with patch("app.generation.generator.settings") as mock_settings:
        _configure_mock_settings(mock_settings)

        chunk = SimpleNamespace(
            candidates=[
                SimpleNamespace(
                    content=SimpleNamespace(
                        parts=[SimpleNamespace(text='{"title":"TCP/IP"}')]
                    )
                )
            ]
        )

        async def stream():
            yield chunk

        mock_generate_stream = AsyncMock(return_value=stream())
        mock_genai.Client.return_value.aio.models.generate_content_stream = (
            mock_generate_stream
        )

        transcript = [
            {"role": "user", "content": "I want to learn TCP/IP."},
            {"role": "assistant", "content": "Any specific focus?"},
            {"role": "user", "content": "Routing and packets."},
        ]

        result = [
            text
            async for text in generate_study_content_stream_from_topic(
                transcript,
                "English",
            )
        ]

        assert result == ['{"title":"TCP/IP"}']

        call_kwargs = mock_generate_stream.call_args.kwargs
        assert call_kwargs["model"] == "gemini-2.5-flash"
        assert "[Student] I want to learn TCP/IP." in call_kwargs["contents"][0].text
        assert "[Assistant] Any specific focus?" in call_kwargs["contents"][0].text
        assert call_kwargs["config"].max_output_tokens == 65536
        assert call_kwargs["config"].thinking_config.thinking_budget == 1024
        assert call_kwargs["config"].thinking_config.include_thoughts is False
        assert "conversation transcript" in call_kwargs["config"].system_instruction
        assert "source_slides: [1]" in call_kwargs["config"].system_instruction


@pytest.mark.asyncio
async def test_generate_study_content_stream_from_topic_with_outline(mock_genai):
    with patch("app.generation.generator.settings") as mock_settings:
        _configure_mock_settings(mock_settings)

        chunk = SimpleNamespace(
            candidates=[
                SimpleNamespace(
                    content=SimpleNamespace(
                        parts=[SimpleNamespace(text='{"title":"TCP/IP"}')]
                    )
                )
            ]
        )

        async def stream():
            yield chunk

        mock_generate_stream = AsyncMock(return_value=stream())
        mock_genai.Client.return_value.aio.models.generate_content_stream = (
            mock_generate_stream
        )

        transcript = [{"role": "user", "content": "Teach me TCP/IP"}]
        outline = {
            "title": "TCP/IP Foundations",
            "scope_summary": "Covers the layered model and packet flow.",
            "core_insight": "Reliability is built on top of unreliable delivery.",
            "prerequisites": ["basic networking vocabulary"],
            "sections": [
                {
                    "heading": "Why TCP/IP",
                    "color": "violet",
                    "learning_goal": "Explain why a layered model exists.",
                    "concepts": ["layering", "abstraction"],
                    "suggested_blocks": ["text", "callout", "key_points"],
                    "pedagogy_notes": "Establish motivation before mechanics.",
                }
            ],
            "estimated_block_count": 18,
        }

        result = [
            text
            async for text in generate_study_content_stream_from_topic(
                transcript,
                "English",
                outline=outline,
            )
        ]

        assert result == ['{"title":"TCP/IP"}']

        call_kwargs = mock_generate_stream.call_args.kwargs
        contents_text = call_kwargs["contents"][0].text
        assert "[Planned Outline]" in contents_text
        assert "TCP/IP Foundations" in contents_text
        sys_instruction = call_kwargs["config"].system_instruction
        assert "The outline is authoritative." in sys_instruction


@pytest.mark.asyncio
async def test_generate_study_content_stream_from_topic_reports_token_truncation(
    mock_genai,
):
    with patch("app.generation.generator.settings") as mock_settings:
        _configure_mock_settings(mock_settings)

        chunk = SimpleNamespace(
            candidates=[
                SimpleNamespace(
                    finish_reason="MAX_TOKENS",
                    content=SimpleNamespace(parts=[SimpleNamespace(text='{"title":')]),
                )
            ]
        )

        async def stream():
            yield chunk

        mock_genai.Client.return_value.aio.models.generate_content_stream = AsyncMock(
            return_value=stream()
        )

        with pytest.raises(GenerationError) as exc_info:
            [
                text
                async for text in generate_study_content_stream_from_topic(
                    [{"role": "user", "content": "All networking topics"}],
                    "English",
                )
            ]

        assert "token limit" in exc_info.value.message
