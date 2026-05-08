from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

SectionColor = Literal["emerald", "amber", "rose", "cyan", "violet", "slate"]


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
    suggested_blocks: list[str] = Field(
        min_length=1,
        max_length=10,
        description=(
            "Block types to render for this section, e.g. 'callout', "
            "'worked_example', 'quiz'. Strong recommendation for the renderer."
        ),
    )
    pedagogy_notes: str = Field(
        min_length=1,
        max_length=500,
        description=(
            "Internal notes for the renderer: which engagement block this "
            "section uses and why, misconceptions to surface, etc. "
            "Not shown to the student."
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
