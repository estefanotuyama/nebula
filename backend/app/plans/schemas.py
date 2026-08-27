from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator

from app.agents.planner.schemas import PlanDraft, PlanDraftItem, PlanPageRange

NonEmptyText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
CoverageState = Literal["not_started", "in_progress", "covered"]
MissingConsent = Literal["no_learner_message", "unseen_proposal", "refused"]


class PlanSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")


class PlanSnapshotItem(PlanDraftItem):
    plan_item_id: UUID

    def as_draft_item(self) -> PlanDraftItem:
        return PlanDraftItem(
            item_key=self.item_key,
            title=self.title,
            objective=self.objective,
            prerequisites=self.prerequisites,
            page_ranges=self.page_ranges,
        )


class PlanSnapshot(PlanSchema):
    schema_version: Literal[1] = 1
    title: NonEmptyText
    overview: NonEmptyText
    goal: NonEmptyText
    # The sources this route was drafted against. Reconstructing them from the item page ranges loses
    # the mapping whenever the Planner justifies none (its rule 19 permits exactly that), and a
    # revision would then be briefed as if the deck did not exist. Rows written before this field
    # existed default to empty, which is what they already reconstructed to.
    source_ids: tuple[UUID, ...] = ()
    # The constraints the route was drafted under. They are not reconstructable from items or
    # overview: a later "reorder these two" would then be briefed without "weekend, no proofs."
    # Rows written before this field existed default to empty, which is what revise already passed.
    constraints: tuple[NonEmptyText, ...] = ()
    items: tuple[PlanSnapshotItem, ...]

    @field_validator("items")
    @classmethod
    def validate_items(cls, items: tuple[PlanSnapshotItem, ...]) -> tuple[PlanSnapshotItem, ...]:
        if not items:
            raise ValueError("a plan snapshot requires at least one item")
        keys = tuple(item.item_key for item in items)
        if len(set(keys)) != len(keys):
            raise ValueError("plan snapshot item keys must be unique")
        return items

    def as_draft(self) -> PlanDraft:
        return PlanDraft(
            title=self.title,
            overview=self.overview,
            items=tuple(item.as_draft_item() for item in self.items),
        )


class CoverageReceipt(PlanSchema):
    kind: Literal["coverage_receipt"] = "coverage_receipt"
    plan_item_id: UUID
    state: CoverageState
    evidence_summary: str | None
    evidence_study_id: UUID | None
    event_seq: int = Field(ge=1)


class PlanDraftReceipt(PlanSchema):
    kind: Literal["plan_draft_receipt"] = "plan_draft_receipt"
    plan_id: UUID
    version: int = Field(ge=1)
    canvas_block_id: UUID
    canvas_version: int = Field(ge=1)
    event_seq: int = Field(ge=1)
    warnings: tuple[str, ...] = ()


class TopicCreateRequest(PlanSchema):
    name: NonEmptyText
    goal: NonEmptyText


class TopicReceipt(PlanSchema):
    kind: Literal["topic_receipt"] = "topic_receipt"
    topic_id: UUID
    name: NonEmptyText
    goal: NonEmptyText
    event_seq: int = Field(ge=1)


class AdoptionReceipt(PlanSchema):
    kind: Literal["adoption_receipt"] = "adoption_receipt"
    plan_id: UUID
    version: int = Field(ge=1)
    topic_id: UUID
    study_id: UUID
    plan_item_id: UUID | None
    event_seq: int = Field(ge=1)


class LessonLaunch(PlanSchema):
    kind: Literal["lesson_launch"] = "lesson_launch"
    topic_id: UUID
    study_id: UUID
    plan_item_id: UUID | None
    run_id: UUID
    route: str


class TopicStudyReceipt(PlanSchema):
    kind: Literal["topic_study_receipt"] = "topic_study_receipt"
    topic_id: UUID
    study_id: UUID
    route: str


class PlanItemView(PlanSchema):
    id: UUID
    item_key: NonEmptyText
    title: NonEmptyText
    objective: NonEmptyText
    prerequisites: tuple[NonEmptyText, ...]
    page_ranges: tuple[PlanPageRange, ...]
    state: CoverageState
    study_id: UUID | None
    has_canvas: bool


class TopicStudyView(PlanSchema):
    id: UUID
    title: NonEmptyText
    language: NonEmptyText
    plan_item_id: UUID | None
    last_activity_at: datetime


class TopicPlanView(PlanSchema):
    id: UUID
    version: int = Field(ge=1)
    title: NonEmptyText
    overview: NonEmptyText
    items: tuple[PlanItemView, ...]


class TopicDashboard(PlanSchema):
    id: UUID
    name: NonEmptyText
    goal: NonEmptyText
    accepted_plan: TopicPlanView | None
    next_plan_item_id: UUID | None
    studies: tuple[TopicStudyView, ...]
