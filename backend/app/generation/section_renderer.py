"""Per-section study rendering for large outlines.

The hybrid pipeline in ``app/studies/stream.py`` calls ``should_render_by_section``
to decide whether a confirmed outline should be rendered in a single Gemini call
(small studies) or fanned out into a preamble + N section calls in parallel
(large studies). This module owns the per-call functions; orchestration lives
in the studies layer.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from google import genai
from google.genai import types

from app.core.config import settings
from app.core.exceptions import GenerationError
from app.generation.schemas import Block, SectionBlocks
from app.generation.section_prompts import (
    build_preamble_system_prompt,
    build_preamble_user_message,
    build_section_system_prompt,
    build_section_user_message,
)
from app.learn.schemas import StudyOutline

# Hybrid threshold: outlines above either of these limits use section-by-section
# rendering. Tuned for Gemini 2.5 Flash's 65k output-token cap — a 22-block study
# with worked_examples and interactives can approach that limit.
SECTION_BLOCK_THRESHOLD = 22
SECTION_COUNT_THRESHOLD = 4


def should_render_by_section(outline: StudyOutline) -> bool:
    """Decide whether a confirmed outline should be rendered section-by-section.

    Above either threshold the single-shot renderer risks hitting the output
    token cap; we fan out instead.
    """
    return (
        outline.estimated_block_count > SECTION_BLOCK_THRESHOLD
        or len(outline.sections) > SECTION_COUNT_THRESHOLD
    )


def _section_config(language: str, system_prompt: str) -> types.GenerateContentConfig:
    thinking_config = None
    if settings.GEMINI_SECTION_THINKING_BUDGET >= 0:
        thinking_config = types.ThinkingConfig(
            thinking_budget=settings.GEMINI_SECTION_THINKING_BUDGET,
            include_thoughts=False,
        )
    return types.GenerateContentConfig(
        temperature=settings.GEMINI_TEMPERATURE,
        max_output_tokens=settings.GEMINI_MAX_OUTPUT_TOKENS,
        thinking_config=thinking_config,
        response_mime_type="application/json",
        response_schema=SectionBlocks,
        system_instruction=system_prompt,
    )


async def _render_blocks(
    user_message: str,
    system_prompt: str,
    language: str,
    label: str,
) -> list[Block]:
    if not settings.GEMINI_API_KEY:
        raise GenerationError("GEMINI_API_KEY not configured")

    client = genai.Client(api_key=settings.GEMINI_API_KEY)
    config = _section_config(language, system_prompt)

    try:
        response = await client.aio.models.generate_content(
            model=settings.GEMINI_MODEL,
            contents=[types.Part(text=user_message)],
            config=config,
        )
    except Exception as e:
        raise GenerationError(f"Gemini {label} render error: {e}") from e

    parsed = response.parsed
    if not parsed:
        raise GenerationError(f"Empty response from Gemini for {label}")
    if not isinstance(parsed, SectionBlocks):
        raise GenerationError(
            f"Gemini returned an unexpected response shape for {label}"
        )

    return list(parsed.blocks)


async def generate_preamble_blocks(
    transcript: Sequence[Any],
    outline: StudyOutline,
    language: str,
) -> list[Block]:
    """Render the opening blocks of the study.

    Lead text + overview key_points + core-concept definition callout.
    """
    return await _render_blocks(
        user_message=build_preamble_user_message(transcript, outline),
        system_prompt=build_preamble_system_prompt(language),
        language=language,
        label="preamble",
    )


async def generate_section_blocks(
    transcript: Sequence[Any],
    outline: StudyOutline,
    section_index: int,
    language: str,
) -> list[Block]:
    """Render the heading + content blocks for one outline section."""
    if section_index < 0 or section_index >= len(outline.sections):
        raise GenerationError(
            f"section_index {section_index} out of range for outline with "
            f"{len(outline.sections)} sections"
        )
    return await _render_blocks(
        user_message=build_section_user_message(transcript, outline, section_index),
        system_prompt=build_section_system_prompt(language),
        language=language,
        label=f"section {section_index}",
    )
