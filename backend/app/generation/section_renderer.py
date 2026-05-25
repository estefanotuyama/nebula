"""Orchestrator for topic-study rendering: dispatches per-block workers.

The planner outputs an outline where each section (and the preamble) is a
list of ``PlannedBlock`` entries — ``(type, brief)`` pairs. This module
builds the per-group ``WorkerContext`` and fans out one worker call per
planned block via ``app.generation.workers``.

The section heading is synthesized here (no LLM call needed) from
``section.heading`` + ``section.color``, then prepended to the rendered
content blocks. This is the one place where the orchestrator emits a block
without going through a worker.

Entry points are stable from the previous (single-call-per-section) design,
so ``app/studies/stream.py`` is unchanged.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from app.core.exceptions import GenerationError
from app.generation.schemas import Block, HeadingBlock
from app.generation.workers import WorkerContext, render_block_group
from app.learn.schemas import StudyOutline


def _build_base_context(
    outline: StudyOutline,
    transcript: Sequence[Any],
    language: str,
    *,
    section_index: int | None,
) -> WorkerContext:
    """Build the ``WorkerContext`` shared by every worker in one group.

    Per-worker sibling briefs are filled in by ``render_block_group``.
    """
    if section_index is None:
        return WorkerContext(
            language=language,
            transcript=transcript,
            study_title=outline.title,
            scope_summary=outline.scope_summary,
            core_insight=outline.core_insight,
        )

    section = outline.sections[section_index]
    return WorkerContext(
        language=language,
        transcript=transcript,
        study_title=outline.title,
        scope_summary=outline.scope_summary,
        core_insight=outline.core_insight,
        section_heading=section.heading,
        learning_goal=section.learning_goal,
        concepts=list(section.concepts),
    )


async def generate_preamble_blocks(
    transcript: Sequence[Any],
    outline: StudyOutline,
    language: str,
) -> list[Block]:
    """Render the study's opening blocks (preamble).

    One worker call per ``PlannedBlock`` in ``outline.preamble_blocks``.
    """
    ctx = _build_base_context(outline, transcript, language, section_index=None)
    return await render_block_group(list(outline.preamble_blocks), ctx)


async def generate_section_blocks(
    transcript: Sequence[Any],
    outline: StudyOutline,
    section_index: int,
    language: str,
) -> list[Block]:
    """Render one outline section: synthesized heading + N worker calls."""
    if section_index < 0 or section_index >= len(outline.sections):
        raise GenerationError(
            f"section_index {section_index} out of range for outline with {len(outline.sections)} sections"
        )

    section = outline.sections[section_index]
    heading = HeadingBlock(
        id="blk_tmp",
        order=1,
        level="1",
        text=section.heading,
        color=section.color,
    )

    ctx = _build_base_context(outline, transcript, language, section_index=section_index)
    content_blocks = await render_block_group(list(section.blocks), ctx)
    return [heading, *content_blocks]
