from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.core.exceptions import GenerationError
from app.generation.schemas import HeadingBlock, SectionBlocks, TextBlock
from app.generation.section_renderer import (
    generate_preamble_blocks,
    generate_section_blocks,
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
    mock_settings.GENERATION_FANOUT_CONCURRENCY = 4


@pytest.fixture
def mock_genai():
    with patch("app.generation.section_renderer.genai") as mock:
        yield mock


@pytest.fixture(autouse=True)
def reset_fanout_semaphore():
    """Reset module-level semaphore between tests so each one constructs a fresh
    one against the mocked settings."""
    import app.generation.section_renderer as sr

    sr._fanout_semaphore = None
    yield
    sr._fanout_semaphore = None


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
    """Transient API errors retry up to the helper's max, then surface."""
    with patch("app.generation.section_renderer.settings") as mock_settings:
        _configure_settings(mock_settings)

        mock_generate = AsyncMock(side_effect=RuntimeError("boom"))
        mock_genai.Client.return_value.aio.models.generate_content = mock_generate

        sleep_mock = AsyncMock()
        with (
            patch("app.core.llm_retry.asyncio.sleep", sleep_mock),
            pytest.raises(GenerationError) as exc_info,
        ):
            await generate_preamble_blocks(
                [{"role": "user", "content": "x"}],
                _outline(),
                "en",
            )
        assert "API error" in exc_info.value.message
        # 1 initial + 2 retries = 3 attempts
        assert mock_generate.call_count == 3


@pytest.mark.asyncio
async def test_section_render_acquires_fanout_semaphore(mock_genai):
    """The fanout semaphore caps concurrent in-flight calls.

    With concurrency=2, three concurrent renders see at most 2 in-flight at any
    time. We track in-flight via a counter incremented before the API call and
    decremented after.
    """
    with patch("app.generation.section_renderer.settings") as mock_settings:
        _configure_settings(mock_settings)
        mock_settings.GENERATION_FANOUT_CONCURRENCY = 2

        import asyncio as _asyncio

        in_flight = 0
        max_in_flight = 0
        lock = _asyncio.Lock()

        async def fake_generate(**_kwargs):
            nonlocal in_flight, max_in_flight
            async with lock:
                in_flight += 1
                max_in_flight = max(max_in_flight, in_flight)
            # Yield so other coroutines have a chance to start.
            await _asyncio.sleep(0)
            await _asyncio.sleep(0)
            async with lock:
                in_flight -= 1
            response = MagicMock()
            response.parsed = SectionBlocks(
                blocks=[TextBlock(id="blk_01", source_slides=[1], order=1, content="x", style="default")]
            )
            return response

        mock_genai.Client.return_value.aio.models.generate_content = AsyncMock(side_effect=fake_generate)

        outline = _outline(section_count=3)
        results = await _asyncio.gather(
            generate_section_blocks([{"role": "user", "content": "x"}], outline, 0, "en"),
            generate_section_blocks([{"role": "user", "content": "x"}], outline, 1, "en"),
            generate_section_blocks([{"role": "user", "content": "x"}], outline, 2, "en"),
        )

        assert len(results) == 3
        assert max_in_flight <= 2


# ---------------------------------------------------------------------------
# parsed=None paths (handled by app.core.llm_retry)
# ---------------------------------------------------------------------------


def _unparsed_response(finish_reason_value: str, text: str | None):
    """Build a mock response with parsed=None."""
    mock_response = MagicMock()
    mock_response.parsed = None
    mock_response.text = text

    finish_reason = MagicMock()
    finish_reason.value = finish_reason_value
    mock_response.candidates = [MagicMock()]
    mock_response.candidates[0].finish_reason = finish_reason
    return mock_response


@pytest.mark.asyncio
async def test_safety_block_raises_immediately_without_retry(mock_genai):
    """A safety-blocked response must raise immediately, not retry."""
    with patch("app.generation.section_renderer.settings") as mock_settings:
        _configure_settings(mock_settings)

        mock_generate = AsyncMock(return_value=_unparsed_response("SAFETY", None))
        mock_genai.Client.return_value.aio.models.generate_content = mock_generate

        with pytest.raises(GenerationError) as exc_info:
            await generate_preamble_blocks(
                [{"role": "user", "content": "x"}],
                _outline(),
                "en",
            )
        assert "safety" in exc_info.value.message.lower()
        assert mock_generate.call_count == 1  # no retries


@pytest.mark.asyncio
async def test_token_overflow_raises_immediately_without_retry(mock_genai):
    """A token-limit response must raise immediately, not retry."""
    with patch("app.generation.section_renderer.settings") as mock_settings:
        _configure_settings(mock_settings)

        mock_generate = AsyncMock(return_value=_unparsed_response("MAX_TOKENS", None))
        mock_genai.Client.return_value.aio.models.generate_content = mock_generate

        with pytest.raises(GenerationError) as exc_info:
            await generate_preamble_blocks(
                [{"role": "user", "content": "x"}],
                _outline(),
                "en",
            )
        assert "token limit" in exc_info.value.message.lower()
        assert mock_generate.call_count == 1  # no retries


@pytest.mark.asyncio
async def test_fallback_json_parse_succeeds_when_parsed_is_none(mock_genai):
    """When parsed=None but response.text contains valid JSON, fallback parse must succeed."""
    with patch("app.generation.section_renderer.settings") as mock_settings:
        _configure_settings(mock_settings)

        valid_json = SectionBlocks(
            blocks=[
                TextBlock(
                    id="blk_01",
                    source_slides=[1],
                    order=1,
                    content="Fallback text.",
                    style="default",
                )
            ]
        ).model_dump_json()

        mock_generate = AsyncMock(return_value=_unparsed_response("STOP", valid_json))
        mock_genai.Client.return_value.aio.models.generate_content = mock_generate

        result = await generate_preamble_blocks(
            [{"role": "user", "content": "x"}],
            _outline(),
            "en",
        )
        assert len(result) == 1
        assert result[0].content == "Fallback text."
