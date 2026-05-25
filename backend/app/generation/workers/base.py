"""Shared context + base prompt used by every per-block worker.

The orchestrator builds one ``WorkerContext`` per group (section or preamble)
and copies it per worker with the appropriate sibling briefs. Workers never
mutate it; they only read.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any

# The worker prompt is intentionally short. The planner already did the
# pedagogical thinking; the schema already encodes the shape. Re-stating
# voice + hard rules here is enough — anything more dilutes the per-type
# addendums where the variance actually lives.
WORKER_BASE_PROMPT = """You are writing one block of a study. Another model already planned what blocks belong in the study and wrote a one-sentence brief for each. You execute one brief now.

Output language: {language}

Voice:
- Direct. "You" language. No hedging, no filler, no "Imagine a magical…", no "Prepare yourself…".
- Every abstract claim gets a concrete anchor (specific name, number, scenario).
- Match the section's tone (heading + learning_goal are supplied below).

Hard rules:
- Output strict JSON matching the requested schema. No prose around the JSON.
- Never invent statistics, citations, or quotes.
- Never emit `source_slides` — this is a topic study with no slide source.
- Set `id` = "blk_tmp" and `order` = 1. The orchestrator renumbers across the study.
- Stay in scope of YOUR brief. Sibling briefs are supplied for coherence — do NOT cover their material.
"""


@dataclass
class WorkerContext:
    """Per-group context passed to each worker call.

    The same instance is used for every worker in one section (or in the
    preamble), with ``sibling_briefs`` swapped per worker so each one sees
    everyone *else*'s brief.
    """

    language: str
    transcript: Sequence[Any]
    # Study-level scaffolding — included in every worker user message so the
    # block can match the study's overall arc.
    study_title: str
    scope_summary: str
    core_insight: str
    # Section-local scaffolding. ``None`` / empty for preamble workers.
    section_heading: str | None = None
    learning_goal: str | None = None
    concepts: list[str] = field(default_factory=list)
    # (type, brief) of every other block in the same group. Lets each worker
    # know what its peers cover without serializing rendering.
    sibling_briefs: list[tuple[str, str]] = field(default_factory=list)


def build_worker_base_prompt(language: str) -> str:
    return WORKER_BASE_PROMPT.format(language=language)
