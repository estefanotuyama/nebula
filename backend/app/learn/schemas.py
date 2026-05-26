from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, model_validator

SectionColor = Literal["emerald", "amber", "rose", "cyan", "violet", "slate"]

# Block types the planner is allowed to plan. Excludes:
# - "heading" — synthesized by the orchestrator from section.heading + color
#   (no LLM call needed; planning it would waste a call).
# - "image_ref" — slides-path only; topic studies have no slide source.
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
    """

    type: PlannedBlockType = Field(
        description=(
            "The block variant to render. Choose deliberately — this is "
            "pedagogical structure, not a styling hint."
        )
    )
    brief: str = Field(
        min_length=10,
        max_length=240,
        description=(
            "One-sentence specification of what this block should cover and "
            "why it belongs here. Concrete and specific (name the concept, "
            "the contrast, the misconception). The renderer treats this as "
            "its assignment, so vague briefs produce vague blocks."
        ),
    )
    widget_type: InteractiveWidgetType | None = Field(
        default=None,
        description=(
            "Required when type='interactive'. Picks which widget the "
            "renderer builds. Omit for all other block types."
        ),
    )

    @model_validator(mode="after")
    def _check_widget_type_matches_block_type(self) -> PlannedBlock:
        """Enforce decision #8.3: widget_type is required iff type='interactive'.

        Without this check, a planner could emit ``type='interactive',
        widget_type=None`` and the worker would have to guess which widget
        shape to build — burning tokens and risking a config mismatch caught
        only at the rendered-block validator. We fail at planner-output time.
        """
        if self.type == "interactive" and self.widget_type is None:
            raise ValueError("widget_type is required when type='interactive'")
        if self.type != "interactive" and self.widget_type is not None:
            raise ValueError(f"widget_type must be omitted when type={self.type!r}")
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
        min_length=1,
        max_length=120,
        description="Short, scannable section title in the study's output language.",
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
        min_length=1,
        max_length=300,
        description="What the student should be able to do after this section. One sentence.",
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
    title: str = Field(
        min_length=1,
        max_length=200,
        description="Study title in the output language.",
    )
    scope_summary: str = Field(
        min_length=1,
        max_length=1000,
        description=(
            "What this study covers and, for broad requests, what is OUT of "
            "scope. Honest about coverage tradeoffs."
        ),
    )
    core_insight: str = Field(
        min_length=1,
        max_length=500,
        description=(
            "The ONE load-bearing idea that makes everything else click. Not a "
            "summary — the insight that, once internalized, unlocks the rest."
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
        ge=10,
        le=40,
        description=(
            "Total expected blocks across the whole study. 15-25 for a focused "
            "single topic, up to 35-40 for a multi-topic exam review."
        ),
    )


class StudyPlanRequest(BaseModel):
    transcript: list[IntakeChatMessage]
    language: str = "en"
    feedback: str | None = None
