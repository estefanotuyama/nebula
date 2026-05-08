"""Per-section study rendering for large outlines.

The hybrid pipeline in ``app/studies/stream.py`` calls ``should_render_by_section``
to decide whether a confirmed outline should be rendered in a single Gemini call
(small studies) or fanned out into a preamble + N section calls in parallel
(large studies). This module owns the per-call functions; orchestration lives
in the studies layer.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
from collections.abc import Sequence
from typing import Any

from google import genai
from google.genai import types
from opentelemetry import trace
from pydantic import ValidationError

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

logger = logging.getLogger(__name__)
tracer = trace.get_tracer(__name__)

_MAX_RETRIES = 2
_RETRY_BASE_DELAY = 2.0  # seconds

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


def _classify_finish_reason(finish_reason: object) -> str:
    """Return a human-readable label for a Gemini finish_reason value.

    Uses the enum's ``.value`` (e.g. ``"SAFETY"``, ``"MAX_TOKENS"``) rather than
    ``str()`` (``"FinishReason.SAFETY"``), so matching is exact and unambiguous.
    Falls back to ``str()`` for non-enum objects.
    """
    if finish_reason is None:
        return "unknown"
    value = getattr(finish_reason, "value", str(finish_reason)).upper()
    if value in {
        "SAFETY",
        "RECITATION",
        "BLOCKLIST",
        "PROHIBITED_CONTENT",
        "SPII",
        "IMAGE_SAFETY",
        "IMAGE_RECITATION",
        "IMAGE_PROHIBITED_CONTENT",
    }:
        return "safety_block"
    if value == "MAX_TOKENS":
        return "token_overflow"
    if value == "STOP":
        return "stop"
    return f"other({value})"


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

    last_error: GenerationError | None = None

    for attempt in range(_MAX_RETRIES + 1):
        if attempt > 0:
            delay = _RETRY_BASE_DELAY * (2 ** (attempt - 1))
            logger.warning(
                "Retrying %s (attempt %d/%d) after %.1fs",
                label,
                attempt + 1,
                _MAX_RETRIES + 1,
                delay,
            )
            await asyncio.sleep(delay)

        with tracer.start_as_current_span(f"gemini.section_render.{label}") as span:
            span.set_attribute("llm.model", settings.GEMINI_MODEL)
            span.set_attribute("llm.label", label)
            span.set_attribute("llm.attempt", attempt + 1)

            try:
                response = await client.aio.models.generate_content(
                    model=settings.GEMINI_MODEL,
                    contents=[types.Part(text=user_message)],
                    config=config,
                )
            except Exception as e:
                span.set_attribute("llm.error", str(e))
                span.record_exception(e)
                last_error = GenerationError(f"Gemini {label} API error: {e}")
                logger.warning(
                    "Gemini API error for %s (attempt %d): %s", label, attempt + 1, e
                )
                continue

            # Inspect finish_reason for diagnostic context
            finish_reason = None
            with contextlib.suppress(AttributeError, IndexError):
                finish_reason = response.candidates[0].finish_reason
            finish_label = _classify_finish_reason(finish_reason)
            span.set_attribute("llm.finish_reason", finish_label)

            parsed = response.parsed

            if not parsed:
                # Log diagnostic info before attempting fallback / raising
                raw_text = getattr(response, "text", None) or ""
                span.set_attribute("llm.parsed", False)
                span.set_attribute("llm.raw_text_preview", raw_text[:1000])
                logger.warning(
                    "Gemini returned unparsed response for %s "
                    "(attempt %d, finish_reason=%s, text_preview=%r)",
                    label,
                    attempt + 1,
                    finish_label,
                    raw_text[:500],
                )

                if finish_label == "safety_block":
                    raise GenerationError(
                        f"Gemini blocked {label} due to safety filters "
                        f"(finish_reason={finish_reason})"
                    )
                if finish_label == "token_overflow":
                    raise GenerationError(
                        f"Gemini hit token limit for {label} — section may be too large"
                    )

                # Attempt manual JSON parse as fallback when schema validation failed
                if raw_text:
                    try:
                        section_blocks = SectionBlocks.model_validate_json(raw_text)
                        span.set_attribute("llm.fallback_parse", True)
                        n_blocks = len(section_blocks.blocks)
                        span.set_attribute("llm.blocks_count", n_blocks)
                        logger.info(
                            "Fallback JSON parse succeeded for %s (%d blocks)",
                            label,
                            len(section_blocks.blocks),
                        )
                        return list(section_blocks.blocks)
                    except (ValidationError, ValueError) as parse_err:
                        span.set_attribute("llm.fallback_parse", False)
                        logger.warning(
                            "Fallback JSON parse failed for %s: %s", label, parse_err
                        )
                        last_error = GenerationError(
                            f"Schema validation failure for {label} "
                            f"(finish_reason={finish_label}): {parse_err}"
                        )
                else:
                    last_error = GenerationError(
                        f"Empty response from Gemini for {label} "
                        f"(finish_reason={finish_label})"
                    )
                continue

            if not isinstance(parsed, SectionBlocks):
                raise GenerationError(
                    f"Gemini returned an unexpected response shape for {label}"
                )

            span.set_attribute("llm.parsed", True)
            span.set_attribute("llm.blocks_count", len(parsed.blocks))
            return list(parsed.blocks)

    if last_error is None:
        attempts = _MAX_RETRIES + 1
        raise GenerationError(f"Gemini {label} failed after {attempts} attempts")
    raise last_error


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
