from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, StringConstraints, field_validator, model_validator

NonEmptyText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


class PlannerSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")


class PlannerAudience(PlannerSchema):
    level: Literal["beginner", "intermediate", "advanced", "mixed"]
    language: NonEmptyText
    relevant_memory: tuple[NonEmptyText, ...]


class PlanPageRange(PlannerSchema):
    source_id: UUID
    start_page: int
    end_page: int

    @model_validator(mode="after")
    def validate_page_order(self) -> "PlanPageRange":
        if self.start_page < 1 or self.end_page < self.start_page:
            raise ValueError("page ranges must start at page one and end at or after their start")
        return self


class PlanDraftItem(PlannerSchema):
    item_key: NonEmptyText
    title: NonEmptyText
    objective: NonEmptyText
    prerequisites: tuple[NonEmptyText, ...]
    page_ranges: tuple[PlanPageRange, ...]


class PlanDraft(PlannerSchema):
    schema_version: Literal[1] = 1
    title: NonEmptyText
    overview: NonEmptyText
    items: tuple[PlanDraftItem, ...]

    @field_validator("items")
    @classmethod
    def validate_items(cls, items: tuple[PlanDraftItem, ...]) -> tuple[PlanDraftItem, ...]:
        if not items:
            raise ValueError("a plan draft requires at least one item")
        item_keys = tuple(item.item_key for item in items)
        key_set = set(item_keys)
        if len(key_set) != len(item_keys):
            raise ValueError("plan draft item keys must be unique")
        if any(item.item_key in item.prerequisites for item in items):
            raise ValueError("plan draft items cannot depend on themselves")
        if any(prerequisite not in key_set for item in items for prerequisite in item.prerequisites):
            raise ValueError("plan draft prerequisites must name returned item keys")
        dependencies = {item.item_key: set(item.prerequisites) for item in items}
        visiting: set[str] = set()
        visited: set[str] = set()

        def has_cycle(item_key: str) -> bool:
            if item_key in visited:
                return False
            if item_key in visiting:
                return True
            visiting.add(item_key)
            cyclic = any(has_cycle(prerequisite) for prerequisite in dependencies[item_key])
            visiting.remove(item_key)
            visited.add(item_key)
            return cyclic

        if any(has_cycle(item_key) for item_key in item_keys):
            raise ValueError("plan draft prerequisites must be acyclic")
        return items


class PlannerSource(PlannerSchema):
    id: UUID
    filename: NonEmptyText
    page_count: int | None


class PlannerGroundingPage(PlannerSchema):
    source_id: UUID
    page_number: int
    title: NonEmptyText | None
    content: NonEmptyText


class PlanBrief(PlannerSchema):
    schema_version: Literal[1] = 1
    goal: NonEmptyText
    audience: PlannerAudience
    constraints: tuple[NonEmptyText, ...]
    source_manifest: tuple[PlannerSource, ...]
    grounding: tuple[PlannerGroundingPage, ...] = ()
    # How many pages the grounding budget dropped. Without it a truncated deck is indistinguishable
    # from a deck that lacks the material, and the Planner bakes that reading into a permanent version.
    grounding_omitted_pages: int = 0
    current_plan: PlanDraft | None
    feedback: NonEmptyText | None
