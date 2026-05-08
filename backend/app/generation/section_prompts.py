"""Prompts for section-by-section rendering of a confirmed study outline.

Used when an outline is large enough that rendering the full study in a single
Gemini call risks hitting the output-token cap. The outline is partitioned into:

- One **preamble** call producing the opening blocks (lead text + overview
  key_points + core-concept definition callout).
- One **section** call per outline section producing the heading + content blocks.

Each call shares a tight system prompt that focuses on prose quality and block
schema compliance for ONE slice — pedagogical structure (ordering, prerequisites,
section colors) is already locked by the outline.
"""

import json
from collections.abc import Sequence
from typing import Any

from app.generation.prompts import (
    BASE_PROMPT,
    TOPIC_GROUNDING_GUIDELINE,
    build_topic_user_message,
)

# Slice the per-block reference (block schemas + decision framework + content
# guidelines) out of the existing BASE_PROMPT so section calls share the same
# block-rendering guidance as the slides path. We drop only the global planning
# scaffold (Phases 1-5, opening pattern) — that work is already done by the
# planner and the preamble call.
_BLOCK_REFERENCE_START = BASE_PROMPT.index("# BLOCK TYPES AND SCHEMAS")
BLOCK_REFERENCE = BASE_PROMPT[_BLOCK_REFERENCE_START:].replace(
    "{grounding_guideline}", TOPIC_GROUNDING_GUIDELINE
)

SECTION_BASE_RULES = """\
You are an expert educator writing one slice of a study that another model already structured. Render the assigned slice as high-quality, schema-valid JSON blocks. Do not redesign — render.

## Output Language
Generate ALL student-facing text in: {language}

## Voice
- Write like a great professor who explains well, not a textbook. Confident, direct, "you" language. No hedging, no filler, no exclamatory hype.
- Every abstract concept gets a concrete anchor (specific names, numbers, scenarios) — never vague "consider a scenario".
- Use analogies that map structure, not surface similarity, and state where they break down.
- Keep paragraphs short. Vary block types so the page is scannable.
- Never use phrases like "Prepare yourself", "It's fascinating", "Imagine a magical…". Direct, useful prose.

## Hard rules
- Output strict JSON matching the requested schema. No prose around it.
- Never invent statistics, citations, or quotes. If a number isn't a well-known fact, don't fabricate it.
- Use `source_slides: [1]` on every block — the schema requires it; for topic studies it is a no-op marker.
- Every block must have a unique `id` (e.g. `blk_01`, `blk_02`) and a sequential `order` integer starting at 1 within YOUR slice. The outer pipeline will renumber across slices.

## Block reference (allowed types)
heading, text, callout (variants: info, warning, tip, example, definition), key_points, comparison (layout: table | cards), timeline (orientation: horizontal | vertical), diagram (diagram_type: flowchart | tree | graph | er | cycle), formula, code, interactive (widget_type: slider_chart | toggle_comparison | input_output | step_simulator), quiz (quiz_type: multiple_choice | true_false | fill_blank), analogy, worked_example, misconception, predict_reveal.

`text` styles: "default" | "lead". `heading` levels: "1" | "2" | "3". `heading.color` (level 1/2 only): "emerald" | "amber" | "rose" | "cyan" | "violet" | "slate". Level-3 headings use `"color": null`.

Keep markdown inline only (`**bold**`, `*italic*`, `` `code` ``). No headers or bullet lists inside `text.content`.

Do NOT emit `image_ref` blocks (this is a topic study with no slide images)."""

PREAMBLE_TASK = """\
## Your task — render the OPENING preamble

Produce the first 3-4 blocks of the study, in this order:

1. **lead text block** (`type: "text"`, `style: "lead"`) — 2-4 sentences directly framing the topic: what it covers, why it matters, the core problem it helps the student understand. No "imagine a…" openings, no dramatic hooks.

2. **key_points block** titled appropriately in the output language (e.g. "What you'll learn") with 3-5 items previewing the main concepts that the planned sections cover. This is an overview, not a full table of contents.

3. **definition callout** (`type: "callout"`, `variant: "definition"`) for the core technical term IF the topic has one — placed after the overview so vocabulary precedes use. Skip this block if there is no single load-bearing term.

4. (optional) Short `text` block (`style: "default"`) restating the **core insight** as a confident, plain-language statement. Use this only if the core_insight isn't already clear from the lead text.

Do NOT emit any heading, quiz, worked_example, or section-content blocks here — those belong to the section calls."""

SECTION_TASK = """\
## Your task — render ONE section

You will be told which section index to render. For that section ONLY:

1. Emit a **heading** block first using the section's `heading` text and `color` exactly. Level 1 heading.
2. Emit content blocks that teach the section's `concepts`. Use the `suggested_blocks` as a strong recommendation — follow them unless a specific block clearly does not fit. You may add 1-2 additional blocks for active engagement (predict_reveal before a counterintuitive concept, quiz after teaching, misconception for a common wrong belief), but do not balloon the count.
3. Aim for 3-7 blocks total per section (heading + 2-6 content blocks). Stop when the section's `learning_goal` is achieved.
4. End the section with a small **key_points** block summarizing 3-5 takeaways IF the section has enough material to warrant it. Skip for very short sections.

You may **reference** other sections by name ("we'll see this in 'Why TCP/IP'…", "as established in 'Layered model'…") since the full outline is shared with you, but DO NOT teach concepts that belong to other sections.

The outer pipeline will renumber `id` and `order` across sections — don't worry about global numbering."""


def _outline_json(outline: Any) -> str:
    if hasattr(outline, "model_dump"):
        outline_dict = outline.model_dump(mode="json")
    else:
        outline_dict = outline
    return json.dumps(outline_dict, ensure_ascii=False, indent=2)


def build_preamble_system_prompt(language: str) -> str:
    return (
        f"{SECTION_BASE_RULES.format(language=language)}\n\n"
        f"{PREAMBLE_TASK}\n\n"
        f"{BLOCK_REFERENCE}"
    )


def build_section_system_prompt(language: str) -> str:
    return (
        f"{SECTION_BASE_RULES.format(language=language)}\n\n"
        f"{SECTION_TASK}\n\n"
        f"{BLOCK_REFERENCE}"
    )


def build_preamble_user_message(
    transcript: Sequence[Any],
    outline: Any,
) -> str:
    transcript_part = build_topic_user_message(transcript)
    return (
        f"{transcript_part}\n\n"
        f"[Planned Outline]\n{_outline_json(outline)}\n\n"
        "Render the preamble blocks now."
    )


def build_section_user_message(
    transcript: Sequence[Any],
    outline: Any,
    section_index: int,
) -> str:
    transcript_part = build_topic_user_message(transcript)
    return (
        f"{transcript_part}\n\n"
        f"[Planned Outline]\n{_outline_json(outline)}\n\n"
        f"Render section index {section_index} (zero-based) only. "
        f"That is the section whose heading appears at "
        f"`sections[{section_index}]` in the outline."
    )
