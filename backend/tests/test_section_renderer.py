from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.core.exceptions import GenerationError
from app.generation.schemas import HeadingBlock, SectionBlocks, TextBlock
from app.generation.section_renderer import (
    SECTION_BLOCK_THRESHOLD,
    SECTION_COUNT_THRESHOLD,
    generate_preamble_blocks,
    generate_section_blocks,
    should_render_by_section,
)
from app.learn.schemas import OutlineSection, StudyOutline


def _outline(section_count: int = 1, estimated_blocks: int = 10) -> StudyOutline:
    return StudyOutline(
        title="Sample",
        scope_summary="Covers the basics.",
        core_insight="The one insight.",
        prerequisites=[],
        sections=[
            OutlineSection(
                heading=f"Section {i + 1}",
                color="cyan",
                learning_goal="Learn it.",
                concepts=["a", "b"],
                suggested_blocks=["text", "key_points"],
                pedagogy_notes="notes",
            )
            for i in range(section_count)
        ],
        estimated_block_count=estimated_blocks,
    )


def _configure_settings(mock_settings):
    mock_settings.GEMINI_API_KEY = "test-key"
    mock_settings.GEMINI_MODEL = "gemini-2.5-flash"
    mock_settings.GEMINI_TEMPERATURE = 0.0
    mock_settings.GEMINI_MAX_OUTPUT_TOKENS = 65536
    mock_settings.GEMINI_THINKING_BUDGET = 1024
    mock_settings.GEMINI_SECTION_THINKING_BUDGET = 768


@pytest.fixture
def mock_genai():
    with patch("app.generation.section_renderer.genai") as mock:
        yield mock


def test_threshold_small_outline_uses_single_shot():
    outline = _outline(section_count=3, estimated_blocks=15)
    assert should_render_by_section(outline) is False


def test_threshold_too_many_blocks_uses_section_pipeline():
    outline = _outline(
        section_count=3,
        estimated_blocks=SECTION_BLOCK_THRESHOLD + 1,
    )
    assert should_render_by_section(outline) is True


def test_threshold_too_many_sections_uses_section_pipeline():
    outline = _outline(
        section_count=SECTION_COUNT_THRESHOLD + 1,
        estimated_blocks=10,
    )
    assert should_render_by_section(outline) is True


@pytest.mark.asyncio
async def test_generate_preamble_blocks_returns_block_list(mock_genai):
    with patch("app.generation.section_renderer.settings") as mock_settings:
        _configure_settings(mock_settings)

        preamble = SectionBlocks(
            blocks=[
                TextBlock(
                    id="blk_01",
                    source_slides=[1],
                    order=1,
                    content="Lead text.",
                    style="lead",
                )
            ]
        )
        mock_response = MagicMock()
        mock_response.parsed = preamble
        mock_generate = AsyncMock(return_value=mock_response)
        mock_genai.Client.return_value.aio.models.generate_content = mock_generate

        result = await generate_preamble_blocks(
            [{"role": "user", "content": "Teach me X"}],
            _outline(),
            "English",
        )

        assert len(result) == 1
        assert result[0].content == "Lead text."

        call_kwargs = mock_generate.call_args.kwargs
        sys_prompt = call_kwargs["config"].system_instruction
        assert "preamble" in sys_prompt
        assert "[Planned Outline]" in call_kwargs["contents"][0].text


@pytest.mark.asyncio
async def test_generate_section_blocks_passes_section_index(mock_genai):
    with patch("app.generation.section_renderer.settings") as mock_settings:
        _configure_settings(mock_settings)

        section = SectionBlocks(
            blocks=[
                HeadingBlock(
                    id="blk_01",
                    source_slides=[1],
                    order=1,
                    level="1",
                    text="Section 2",
                    color="cyan",
                ),
            ]
        )
        mock_response = MagicMock()
        mock_response.parsed = section
        mock_generate = AsyncMock(return_value=mock_response)
        mock_genai.Client.return_value.aio.models.generate_content = mock_generate

        outline = _outline(section_count=3)
        await generate_section_blocks(
            [{"role": "user", "content": "Teach me X"}],
            outline,
            section_index=1,
            language="English",
        )

        contents_text = mock_generate.call_args.kwargs["contents"][0].text
        assert "section index 1" in contents_text


@pytest.mark.asyncio
async def test_generate_section_blocks_validates_index(mock_genai):
    with patch("app.generation.section_renderer.settings") as mock_settings:
        _configure_settings(mock_settings)

        outline = _outline(section_count=2)
        with pytest.raises(GenerationError) as exc_info:
            await generate_section_blocks(
                [{"role": "user", "content": "x"}],
                outline,
                section_index=5,
                language="en",
            )
        assert "out of range" in exc_info.value.message


@pytest.mark.asyncio
async def test_section_render_wraps_api_errors(mock_genai):
    with patch("app.generation.section_renderer.settings") as mock_settings:
        _configure_settings(mock_settings)

        mock_generate = AsyncMock(side_effect=RuntimeError("boom"))
        mock_genai.Client.return_value.aio.models.generate_content = mock_generate

        with pytest.raises(GenerationError) as exc_info:
            await generate_preamble_blocks(
                [{"role": "user", "content": "x"}],
                _outline(),
                "en",
            )
        assert "preamble render error" in exc_info.value.message
