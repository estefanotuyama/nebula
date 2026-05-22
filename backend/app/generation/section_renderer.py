"""Per-section study rendering for confirmed outlines.

The pipeline in ``app/studies/stream.py`` always renders topic studies as
preamble + N section calls in parallel. This module owns the per-call
functions; orchestration lives in the studies layer.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Sequence
from typing import Any

from google import genai
from google.genai import types

from app.core.config import settings
from app.core.exceptions import GenerationError
from app.core.llm_retry import call_with_retry
from app.generation.schemas import Block, SectionBlocks
from app.generation.section_prompts import (
    build_preamble_system_prompt,
    build_preamble_user_message,
    build_section_system_prompt,
    build_section_user_message,
)
from app.learn.schemas import StudyOutline

logger = logging.getLogger(__name__)


# Bounds the number of concurrent Gemini calls during outline fanout. Without a
# cap, a 8-section outline would fire 9 calls at once (preamble + 8) and risk
# rate-limit errors. The semaphore is module-level so it spans every concurrent
# study generation in the process.
_fanout_semaphore: asyncio.Semaphore | None = None


def _get_fanout_semaphore() -> asyncio.Semaphore:
    global _fanout_semaphore
    if _fanout_semaphore is None:
        _fanout_semaphore = asyncio.Semaphore(settings.GENERATION_FANOUT_CONCURRENCY)
    return _fanout_semaphore


def _section_config(language: str, system_prompt: str) -> types.GenerateContentConfig:
    thinking_config = None
    if settings.GEMINI_SECTION_THINKING_BUDGET >= 0:
        thinking_config = types.ThinkingConfig(
            thinking_budget=settings.GEMINI_SECTION_THINKING_BUDGET,
            include_thoughts=False,
        )
    return types.GenerateContentConfig(
        temperature=settings.GEMINI_TEMPERATURE,
        # Tighter than the global default — sections are schema-capped at 8
        # blocks, so 12k tokens is generous. Lowering the ceiling turns
        # runaway emissions into fast-fail signals instead of full-budget burns.
        max_output_tokens=settings.GEMINI_SECTION_MAX_OUTPUT_TOKENS,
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

    async def _request() -> object:
        return await client.aio.models.generate_content(
            model=settings.GEMINI_MODEL,
            contents=[types.Part(text=user_message)],
            config=config,
        )

    async with _get_fanout_semaphore():
        section_blocks = await call_with_retry(
            request_fn=_request,
            schema_cls=SectionBlocks,
            label=f"section_render.{label}",
        )
    return list(section_blocks.blocks)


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
            f"section_index {section_index} out of range for outline with {len(outline.sections)} sections"
        )
    return await _render_blocks(
        user_message=build_section_user_message(transcript, outline, section_index),
        system_prompt=build_section_system_prompt(language),
        language=language,
        label=f"section_{section_index}",
    )
