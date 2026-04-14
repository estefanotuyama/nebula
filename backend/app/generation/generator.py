from collections.abc import AsyncGenerator

from google import genai
from google.genai import types

from app.core.config import settings
from app.core.exceptions import GenerationError
from app.generation.parser import ParsedSlide, ParsedSlides
from app.generation.prompts import format_system_prompt
from app.generation.schemas import StudyContent


def _build_content_parts(slide: ParsedSlide) -> list[types.Part]:
    parts: list[types.Part] = [types.Part(text=slide.text)]

    if slide.notes:
        parts.append(types.Part(text=f"[Notes]\n{slide.notes}"))

    for img in slide.images:
        parts.append(
            types.Part.from_bytes(
                data=img.data,
                mime_type=img.mime_type,
            )
        )

    return parts


def _build_contents(parsed: ParsedSlides) -> list[types.Part]:
    contents: list[types.Part] = []
    for slide in parsed.slides:
        slide_parts: list[types.Part] = [types.Part(text=f"[Slide {slide.number}]")]
        slide_parts.extend(_build_content_parts(slide))
        contents.extend(slide_parts)
    return contents


def generate_study_content(
    parsed: ParsedSlides,
    language: str,
) -> StudyContent:
    """Generate study content from parsed slides using Gemini API.

    :param parsed: Extracted slide content (text, notes, images).
    :param language: Output language code (e.g., "en", "pt").
    :returns: Structured StudyContent with title, summary, and blocks.
    :raises GenerationError: If API key missing or API call fails.
    """
    if not settings.GEMINI_API_KEY:
        raise GenerationError("GEMINI_API_KEY not configured")

    client = genai.Client(api_key=settings.GEMINI_API_KEY)
    contents = _build_contents(parsed)

    generation_config = types.GenerateContentConfig(
        temperature=settings.GEMINI_TEMPERATURE,
        response_mime_type="application/json",
        response_schema=StudyContent,
        system_instruction=format_system_prompt(language),
    )

    try:
        response = client.models.generate_content(
            model=settings.GEMINI_MODEL,
            contents=contents,
            config=generation_config,
        )
    except Exception as e:
        raise GenerationError(f"Gemini API error: {e}") from e

    if not response.parsed:
        raise GenerationError("Empty response from Gemini")

    return response.parsed


async def generate_study_content_stream(
    parsed: ParsedSlides,
    language: str,
) -> AsyncGenerator[tuple[str, str], None]:
    """Stream study content generation with thought summaries.

    :param parsed: Extracted slide content (text, notes, images).
    :param language: Output language code (e.g., "en", "pt").
    :yields: Tuples of (chunk_type, text).
        - chunk_type: "thought" for thought summaries, "text" for content
    :raises GenerationError: If API key missing or API call fails.
    """
    if not settings.GEMINI_API_KEY:
        raise GenerationError("GEMINI_API_KEY not configured")

    client = genai.Client(api_key=settings.GEMINI_API_KEY)
    contents = _build_contents(parsed)

    generation_config = types.GenerateContentConfig(
        temperature=settings.GEMINI_TEMPERATURE,
        response_mime_type="application/json",
        response_schema=StudyContent,
        system_instruction=format_system_prompt(language),
        thinking_config=types.ThinkingConfig(
            include_thoughts=True,
        ),
    )

    try:
        async for chunk in await client.aio.models.generate_content_stream(
            model=settings.GEMINI_MODEL,
            contents=contents,
            config=generation_config,
        ):
            if not chunk.candidates or not chunk.candidates[0].content:
                continue
            for part in chunk.candidates[0].content.parts:
                if not part.text:
                    continue
                if part.thought:
                    yield ("thought", part.text)
                else:
                    yield ("text", part.text)
    except Exception as e:
        raise GenerationError(f"Gemini API error: {e}") from e
