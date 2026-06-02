from __future__ import annotations

from typing import Any, Literal, get_args

from pydantic import BaseModel, Field, field_validator, model_validator

SectionColor = Literal["emerald", "amber", "rose", "cyan", "violet", "slate"]

InteractiveWidgetType = Literal[
    "slider_chart",
    "toggle_comparison",
    "input_output",
    "step_simulator",
]

# Block types the planner is allowed to plan. Excludes:
# - "heading" — synthesized by the orchestrator from section.heading + color
#   (no LLM call needed; planning it would waste a call).
# - "image_ref" — slides-path only; topic studies have no slide source.
#
# Encoded as a ``Literal`` so OpenAI Structured Outputs treats it as a strict
# enum at decode time — bad values can't be emitted, ``ValidationError``
# during ``.parse()`` becomes unreachable on this field. The companion
# ``SCHEMA_BY_TYPE`` dispatch table in ``app/generation/workers`` is
# cross-checked against ``PLANNED_BLOCK_TYPES`` so they can't drift (see
# ``test_schema_by_type_covers_every_planned_block_type``).
PlannedBlockType = Literal[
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
]

# Single source of truth: derived from the Literal so adding a type means
# editing one place. Used by tests + the legacy-widget-fold below.
PLANNED_BLOCK_TYPES: frozenset[str] = frozenset(get_args(PlannedBlockType))

_INTERACTIVE_WIDGET_NAMES: frozenset[str] = frozenset(get_args(InteractiveWidgetType))


class PlannedBlock(BaseModel):
    """One block the planner has committed to producing.

    The (type, brief) pair is the load-bearing planner decision. The orchestrator
    dispatches one worker call per planned block; the worker fills the brief
    using a narrow Pydantic schema specific to ``type``.

    For ``type='interactive'`` blocks the brief must start with the widget
    name (e.g. ``"slider_chart: walk through the cost-vs-cache tradeoff"``).
    The interactive worker reads the prefix to pick the widget shape — we
    don't carry a separate ``widget_type`` field because the brief already
    has to convey what the widget should do, and a dedicated enum adds
    schema surface for zero information gain.
    """

    type: PlannedBlockType = Field(
        description=(
            "The block variant to render. Choose deliberately — this is "
            "pedagogical structure, not a styling hint."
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

    @model_validator(mode="before")
    @classmethod
    def _fold_legacy_widget_type(cls, data: Any) -> Any:
        """Backcompat: outlines stored before the widget_type field was removed
        carry ``widget_type`` as a sibling of ``type``/``brief``. Pydantic's
        default ``extra="ignore"`` silently drops it, which loses the user's
        original widget choice on retry — the interactive worker then defaults
        to ``toggle_comparison`` instead. Fold the legacy field into the brief
        prefix (the new contract) before the rest of validation runs.

        Only fires for legacy data (dict input with stray ``widget_type``).
        New planner output never has this key.
        """
        if not isinstance(data, dict):
            return data
        widget_type = data.pop("widget_type", None)
        if widget_type and data.get("type") == "interactive" and widget_type in _INTERACTIVE_WIDGET_NAMES:
            brief = str(data.get("brief", "")).strip()
            # Only prepend if the brief doesn't already start with any
            # recognized widget prefix — don't double-stack.
            already_prefixed = any(brief.lower().startswith(f"{w}:") for w in _INTERACTIVE_WIDGET_NAMES)
            if not already_prefixed:
                data["brief"] = f"{widget_type}: {brief}" if brief else f"{widget_type}:"
        return data


class IntakeChatMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str


class IntakeChatRequest(BaseModel):
    message: str
    history: list[IntakeChatMessage] = Field(default_factory=list)
    language: str = "en"

    @field_validator("message")
    @classmethod
    def message_not_empty(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("Message cannot be empty")
        return v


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
