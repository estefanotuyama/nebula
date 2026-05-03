from collections.abc import AsyncGenerator, Sequence
from typing import Any, Literal

from google import genai
from google.genai import types

from app.core.config import settings
from app.core.exceptions import GenerationError
from app.generation.normalizer import normalize_study_content
from app.generation.parser import ParsedSlide, ParsedSlides
from app.generation.prompts import (
    build_topic_user_message,
    build_topic_with_outline_user_message,
    format_system_prompt,
)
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


def _build_topic_contents(transcript: Sequence[Any]) -> list[types.Part]:
    return [types.Part(text=build_topic_user_message(transcript))]


def _build_topic_with_outline_contents(
    transcript: Sequence[Any],
    outline: Any,
) -> list[types.Part]:
    return [types.Part(text=build_topic_with_outline_user_message(transcript, outline))]


def _generation_config(
    language: str,
    source_type: Literal["file", "topic", "topic_with_outline"],
) -> types.GenerateContentConfig:
    thinking_config = None
    if settings.GEMINI_THINKING_BUDGET >= 0:
        thinking_config = types.ThinkingConfig(
            thinking_budget=settings.GEMINI_THINKING_BUDGET,
            include_thoughts=False,
        )

    return types.GenerateContentConfig(
        temperature=settings.GEMINI_TEMPERATURE,
        max_output_tokens=settings.GEMINI_MAX_OUTPUT_TOKENS,
        thinking_config=thinking_config,
        response_mime_type="application/json",
        response_schema=StudyContent,
        system_instruction=format_system_prompt(language, source_type),
    )


def _finish_reason_name(reason: Any) -> str:
    if reason is None:
        return ""
    return str(getattr(reason, "name", reason))


def _raise_for_finish_reason(chunk: Any) -> None:
    if not chunk.candidates:
        return

    reason = _finish_reason_name(getattr(chunk.candidates[0], "finish_reason", None))
    if reason in {"", "STOP", "FINISH_REASON_UNSPECIFIED"}:
        return

    if reason == "MAX_TOKENS":
        raise GenerationError(
            "Gemini stopped before finishing the study JSON because the output "
            "hit the token limit. Try generating a narrower study."
        )

    raise GenerationError(f"Gemini stopped generation early: {reason}")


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
    generation_config = _generation_config(language, "file")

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

    return normalize_study_content(response.parsed)


async def generate_study_content_stream(
    parsed: ParsedSlides,
    language: str,
) -> AsyncGenerator[str, None]:
    """Stream study content generation from parsed slides using Gemini API.

    :param parsed: Extracted slide content (text, notes, images).
    :param language: Output language code (e.g., "en", "pt").
    :yields: JSON text chunks of the generated content.
    :raises GenerationError: If API key missing or API call fails.
    """
    if not settings.GEMINI_API_KEY:
        raise GenerationError("GEMINI_API_KEY not configured")

    client = genai.Client(api_key=settings.GEMINI_API_KEY)
    contents = _build_contents(parsed)
    generation_config = _generation_config(language, "file")

    try:
        async for chunk in await client.aio.models.generate_content_stream(
            model=settings.GEMINI_MODEL,
            contents=contents,
            config=generation_config,
        ):
            if not chunk.candidates or not chunk.candidates[0].content:
                _raise_for_finish_reason(chunk)
                continue
            for part in chunk.candidates[0].content.parts:
                if part.text:
                    yield part.text
            _raise_for_finish_reason(chunk)
    except Exception as e:
        if isinstance(e, GenerationError):
            raise
        raise GenerationError(f"Gemini API error: {e}") from e


async def generate_study_content_stream_from_topic(
    transcript: Sequence[Any],
    language: str,
    outline: Any | None = None,
) -> AsyncGenerator[str, None]:
    """Stream study content generation from an intake transcript using Gemini API.

    If ``outline`` is provided, the renderer follows the confirmed plan.
    """
    if not settings.GEMINI_API_KEY:
        raise GenerationError("GEMINI_API_KEY not configured")

    client = genai.Client(api_key=settings.GEMINI_API_KEY)

    if outline is not None:
        contents = _build_topic_with_outline_contents(transcript, outline)
        generation_config = _generation_config(language, "topic_with_outline")
    else:
        contents = _build_topic_contents(transcript)
        generation_config = _generation_config(language, "topic")

    try:
        async for chunk in await client.aio.models.generate_content_stream(
            model=settings.GEMINI_MODEL,
            contents=contents,
            config=generation_config,
        ):
            if not chunk.candidates or not chunk.candidates[0].content:
                _raise_for_finish_reason(chunk)
                continue
            for part in chunk.candidates[0].content.parts:
                if part.text:
                    yield part.text
            _raise_for_finish_reason(chunk)
    except Exception as e:
        if isinstance(e, GenerationError):
            raise
        raise GenerationError(f"Gemini API error: {e}") from e
