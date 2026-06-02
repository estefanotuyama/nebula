"""Generate study content from parsed slides via a multimodal Gemini call.

The slides path is one large structured-output call: text + images per
slide, output_type=StudyContent. The orchestrator-worker pipeline lives in
``app/generation/workers`` and ``app/studies/stream.py``; this module only
covers the slides-upload flow.
"""

from __future__ import annotations

import logging

import httpx
from pydantic_ai import Agent, BinaryContent
from pydantic_ai.exceptions import (
    ContentFilterError,
    IncompleteToolCall,
    ModelAPIError,
    UnexpectedModelBehavior,
)
from pydantic_ai.models.google import GoogleModel, GoogleModelSettings
from pydantic_ai.providers.google import GoogleProvider

from app.core.config import settings
from app.core.exceptions import GenerationError
from app.generation.normalizer import normalize_study_content
from app.generation.parser import ParsedSlide, ParsedSlides
from app.generation.prompts import format_system_prompt
from app.generation.schemas import StudyContent

logger = logging.getLogger(__name__)

# UserContent items Pydantic AI accepts in the prompt list.
type _ContentPart = str | BinaryContent


def _slide_parts(slide: ParsedSlide) -> list[_ContentPart]:
    parts: list[_ContentPart] = [f"[Slide {slide.number}]", slide.text]
    if slide.notes:
        parts.append(f"[Notes]\n{slide.notes}")
    for img in slide.images:
        # Anchor each image with its exact (slide_number, image_index) so an
        # image_ref block can copy them verbatim. The pipeline joins on this
        # pair to attach the hosted URL — guessed indices would never match.
        parts.append(f"[Image slide_number={img.slide_number} image_index={img.image_index}]")
        parts.append(BinaryContent(data=img.data, media_type=img.mime_type))
    return parts


def _build_prompt(parsed: ParsedSlides) -> list[_ContentPart]:
    parts: list[_ContentPart] = []
    for slide in parsed.slides:
        parts.extend(_slide_parts(slide))
    return parts


def _build_agent(language: str) -> Agent[None, StudyContent]:
    if not settings.GEMINI_API_KEY:
        raise GenerationError("GEMINI_API_KEY not configured")

    model = GoogleModel(
        settings.GEMINI_MODEL,
        provider=GoogleProvider(api_key=settings.GEMINI_API_KEY),
    )
    return Agent(
        model,
        output_type=StudyContent,
        instructions=format_system_prompt(language),
        name="slides",
        model_settings=GoogleModelSettings(
            temperature=settings.GEMINI_TEMPERATURE,
            max_tokens=settings.GEMINI_MAX_OUTPUT_TOKENS,
            timeout=settings.GEMINI_REQUEST_TIMEOUT,
            google_thinking_config={"thinking_budget": settings.GEMINI_THINKING_BUDGET},
        ),
        output_retries=2,
    )


async def generate_study_content(
    parsed: ParsedSlides,
    language: str,
) -> StudyContent:
    """Generate study content from parsed slides using Gemini.

    :param parsed: Extracted slide content (text, notes, images).
    :param language: Output language code (e.g., "en", "pt").
    :returns: Validated ``StudyContent`` (already passed through the normalizer).
    :raises GenerationError: If API key missing or generation fails.
    """
    agent = _build_agent(language)
    prompt = _build_prompt(parsed)

    try:
        result = await agent.run(prompt)
    except ContentFilterError as e:
        raise GenerationError("Slides generation was blocked by content filters") from e
    except IncompleteToolCall as e:
        raise GenerationError(
            "Gemini stopped before finishing the study JSON because the output "
            "hit the token limit. Try generating a narrower study.",
            user_message=(
                "The model couldn't fit a full study in one response. "
                "Try a narrower topic and generate again."
            ),
        ) from e
    except httpx.TimeoutException as e:
        # The call exceeded GEMINI_REQUEST_TIMEOUT. Without this the detached
        # pipeline would hang forever with no error and the UI would spin.
        raise GenerationError(
            "Gemini did not respond within the request timeout.",
            user_message=("Generation took too long and timed out. Try again, or upload a smaller deck."),
        ) from e
    except (ModelAPIError, UnexpectedModelBehavior) as e:
        raise GenerationError(f"Gemini API error: {e}") from e

    return normalize_study_content(result.output)
