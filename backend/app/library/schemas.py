from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict


class Schema(BaseModel):
    model_config = ConfigDict(extra="forbid")


class LibraryTopicView(Schema):
    id: UUID
    name: str
    goal: str


class LibraryStudyView(Schema):
    id: UUID
    title: str
    language: str
    last_activity_at: datetime


class LibraryResponse(Schema):
    topics: tuple[LibraryTopicView, ...]
    studies: tuple[LibraryStudyView, ...]
