from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class PlanSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")


CoverageState = Literal["not_started", "in_progress", "covered"]


class CoverageReceipt(PlanSchema):
    kind: Literal["coverage_receipt"] = "coverage_receipt"
    plan_item_id: UUID
    state: CoverageState
    evidence_summary: str | None
    evidence_study_id: UUID | None
    event_seq: int = Field(ge=1)
