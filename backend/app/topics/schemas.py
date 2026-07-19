from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class TopicSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")


class StartLessonCommand(TopicSchema):
    plan_item_id: UUID | None = None
    client_request_id: UUID


class CreateTopicStudyCommand(TopicSchema):
    client_request_id: UUID


class AcceptPlanCommand(TopicSchema):
    version: int = Field(ge=1)


class SoftDeleteReceipt(TopicSchema):
    id: UUID
    deleted: bool
