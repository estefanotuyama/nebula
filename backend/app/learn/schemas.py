from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, model_validator

SectionColor = Literal["emerald", "amber", "rose", "cyan", "violet", "slate"]

# Block types the planner is allowed to plan. Excludes:
# - "heading" — synthesized by the orchestrator from section.heading + color
#   (no LLM call needed; planning it would waste a call).
# - "image_ref" — slides-path only; topic studies have no slide source.
#
# Kept as a plain ``frozenset`` (not a Pydantic ``Literal``) because emitting
# this as a 14-value enum *inside* a nested array of objects pushes Gemini's
# constraint compiler past its "too many states for serving" budget. The
# prompt lists the valid types and a ``model_validator`` rejects anything
# outside the set at parse time — schema-level enforcement at the cost of a
# broken planner is the wrong trade.
PLANNED_BLOCK_TYPES: frozenset[str] = frozenset(
    {
        "text",
        "callout",
        "key_points",
        "comparison",
        "timeline",
        "diagram",
        "formula",
        "code",
        "interactive",
        "quiz",
        "analogy",
        "worked_example",
        "misconception",
        "predict_reveal",
    }
)

# Public alias — kept as ``str`` so type hints downstream stay readable, but
# the *actual* schema constraint is enforced by the validator below.
PlannedBlockType = str

InteractiveWidgetType = Literal[
    "slider_chart",
    "toggle_comparison",
    "input_output",
    "step_simulator",
]


class PlannedBlock(BaseModel):
    """One block the planner has committed to producing.

    The (type, brief) pair is the load-bearing planner decision. The orchestrator
    dispatches one worker call per planned block; the worker fills the brief
    using a narrow Pydantic schema specific to ``type``.

    For ``type='interactive'`` blocks the brief must start with the widget
    name (e.g. ``"slider_chart: walk through the cost-vs-cache tradeoff"``).
    The interactive worker parses the prefix to pick the widget shape — we
    don't carry a separate ``widget_type`` field because a nullable enum
    inside a deeply nested array overflows Gemini's constraint compiler.
    """

    type: str = Field(
        description=(
            "The block variant to render. Choose deliberately — this is "
            "pedagogical structure, not a styling hint. Must be one of: "
            "text, callout, key_points, comparison, timeline, diagram, "
            "formula, code, interactive, quiz, analogy, worked_example, "
            "misconception, predict_reveal."
        )
    )
    brief: str = Field(
        description=(
            "One-sentence specification of what this block should cover and "
            "why it belongs here. Concrete and specific (name the concept, "
            "the contrast, the misconception). The renderer treats this as "
            "its assignment, so vague briefs produce vague blocks. Aim for "
            "10-240 characters; the prompt enforces this softly.\n"
            "For type='interactive' blocks, START the brief with the widget "
            "name followed by ': ' — one of slider_chart, toggle_comparison, "
            "input_output, step_simulator. Example: "
            '"slider_chart: walk through cost vs cache-hit-rate."'
        ),
    )

    @model_validator(mode="after")
    def _check_type_in_valid_set(self) -> PlannedBlock:
        """Reject planner output whose ``type`` is not in the known set.

        We took ``type`` off the JSON Schema (see ``PLANNED_BLOCK_TYPES`` note)
        so this is the only line of defence — without it a hallucinated type
        would propagate to ``SCHEMA_BY_TYPE`` and raise ``KeyError`` at
        worker dispatch time. Failing here is cheaper and more legible.
        """
        if self.type not in PLANNED_BLOCK_TYPES:
            raise ValueError(
                f"PlannedBlock.type={self.type!r} is not a valid block type. "
                f"Valid types: {sorted(PLANNED_BLOCK_TYPES)}"
            )
        return self


class IntakeChatMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str


class IntakeChatRequest(BaseModel):
    message: str
    history: list[IntakeChatMessage] = Field(default_factory=list)
    language: str = "en"


class OutlineSection(BaseModel):
    heading: str = Field(
        description="Short, scannable section title in the study's output language. Aim for ≤ 120 chars.",
    )
    color: SectionColor = Field(
        description=(
            "Semantic section color. slate=neutral intro, "
            "violet=motivation/why, cyan=technical deep-dive, "
            "emerald=solutions/best-practice, amber=pitfalls/tradeoffs, "
            "rose=anti-patterns. A typical study uses 3-5 colors."
        ),
    )
    learning_goal: str = Field(
        description=(
            "What the student should be able to do after this section. One sentence, aim for ≤ 300 chars."
        ),
    )
    concepts: list[str] = Field(
        min_length=1,
        max_length=10,
        description=(
            "Atomic concepts taught in this section, in teaching order. Each is "
            "a single idea that takes one explanation to communicate. Max 10 — "
            "if you need more, split the section."
        ),
    )
    blocks: list[PlannedBlock] = Field(
        min_length=1,
        max_length=8,
        description=(
            "Ordered list of blocks to render for this section. Each entry "
            "is a (type, brief) pair that the renderer treats as authoritative. "
            "The heading block is synthesized automatically from "
            "section.heading + color — do NOT include it here."
        ),
    )


class StudyOutline(BaseModel):
    title: str = Field(description="Study title in the output language. Aim for ≤ 200 chars.")
    scope_summary: str = Field(
        description=(
            "What this study covers and, for broad requests, what is OUT of "
            "scope. Honest about coverage tradeoffs. Aim for ≤ 1000 chars."
        ),
    )
    core_insight: str = Field(
        description=(
            "The ONE load-bearing idea that makes everything else click. Not a "
            "summary — the insight that, once internalized, unlocks the rest. "
            "Aim for ≤ 500 chars."
        ),
    )
    prerequisites: list[str] = Field(
        max_length=10,
        description=(
            "Concepts the student is assumed to already know. The renderer may "
            "reference but will not teach these."
        ),
    )
    preamble_blocks: list[PlannedBlock] = Field(
        min_length=1,
        max_length=4,
        description=(
            "Ordered opening blocks of the study (before the first section). "
            "Typically: lead text → key_points overview → definition callout "
            "(if the topic has a load-bearing term). At most 4."
        ),
    )
    sections: list[OutlineSection] = Field(
        min_length=1,
        max_length=8,
        description=(
            "Ordered sections. Hard cap at 8 — if you need more, you are "
            "treating items as sections instead of clustering them."
        ),
    )
    estimated_block_count: int = Field(
        description=(
            "Total expected blocks across the whole study. Aim for 15-25 for a "
            "focused single topic, up to 35-40 for a multi-topic exam review."
        ),
    )


class StudyPlanRequest(BaseModel):
    transcript: list[IntakeChatMessage]
    language: str = "en"
    feedback: str | None = None
