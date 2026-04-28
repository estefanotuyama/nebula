from unittest.mock import MagicMock, patch

import pytest

from app.core.exceptions import GenerationError
from app.generation.generator import generate_study_content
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


def test_generate_study_content_missing_api_key(mock_genai):
    with patch("app.generation.generator.settings") as mock_settings:
        mock_settings.GEMINI_API_KEY = ""
        mock_settings.GEMINI_MODEL = "gemini-2.5-flash"
        mock_settings.GEMINI_TEMPERATURE = 0.0

        parsed = _make_parsed_slides()

        with pytest.raises(GenerationError) as exc_info:
            generate_study_content(parsed, "en")

        assert "not configured" in exc_info.value.message


def test_generate_study_content_success(mock_genai):
    with patch("app.generation.generator.settings") as mock_settings:
        mock_settings.GEMINI_API_KEY = "test-key"
        mock_settings.GEMINI_MODEL = "gemini-2.5-flash"
        mock_settings.GEMINI_TEMPERATURE = 0.0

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
        mock_settings.GEMINI_API_KEY = "test-key"
        mock_settings.GEMINI_MODEL = "gemini-2.5-flash"
        mock_settings.GEMINI_TEMPERATURE = 0.0

        parsed = _make_parsed_slides(text="Test")

        mock_genai.Client.return_value.models.generate_content.side_effect = (
            RuntimeError("Rate limit exceeded")
        )

        with pytest.raises(GenerationError) as exc_info:
            generate_study_content(parsed, "en")

        assert "Gemini API error" in exc_info.value.message


def test_generate_study_content_empty_response(mock_genai):
    with patch("app.generation.generator.settings") as mock_settings:
        mock_settings.GEMINI_API_KEY = "test-key"
        mock_settings.GEMINI_MODEL = "gemini-2.5-flash"
        mock_settings.GEMINI_TEMPERATURE = 0.0

        parsed = _make_parsed_slides(text="Test")

        _setup_mock_response(mock_genai, None)

        with pytest.raises(GenerationError) as exc_info:
            generate_study_content(parsed, "en")

        assert "Empty response" in exc_info.value.message


def test_generate_study_content_with_images(mock_genai):
    with patch("app.generation.generator.settings") as mock_settings:
        mock_settings.GEMINI_API_KEY = "test-key"
        mock_settings.GEMINI_MODEL = "gemini-2.5-flash"
        mock_settings.GEMINI_TEMPERATURE = 0.0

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
