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
    heading: str
    color: SectionColor
    learning_goal: str
    concepts: list[str]
    suggested_blocks: list[str]
    pedagogy_notes: str


class StudyOutline(BaseModel):
    title: str
    scope_summary: str
    core_insight: str
    prerequisites: list[str]
    sections: list[OutlineSection]
    estimated_block_count: int


class StudyPlanRequest(BaseModel):
    transcript: list[IntakeChatMessage]
    language: str = "en"
    feedback: str | None = None
