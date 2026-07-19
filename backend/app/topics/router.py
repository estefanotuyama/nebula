from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.dependencies import current_user
from app.core.models import User
from app.plans.schemas import AdoptionReceipt, LessonLaunch, TopicDashboard, TopicStudyReceipt
from app.runs.runtime import RunRuntime
from app.topics.schemas import (
    AcceptPlanCommand,
    CreateTopicStudyCommand,
    SoftDeleteReceipt,
    StartLessonCommand,
)
from app.topics.service import get_topic_dashboard, set_topic_deleted

router = APIRouter(tags=["topics"])
CurrentUser = Annotated[User, Depends(current_user)]
DatabaseSession = Annotated[AsyncSession, Depends(get_db)]


def _runtime(request: Request) -> RunRuntime:
    return request.app.state.runtime


@router.post("/plans/{plan_id}/accept", response_model=AdoptionReceipt)
async def accept_plan(
    request: Request,
    user: CurrentUser,
    plan_id: UUID,
    command: AcceptPlanCommand,
) -> AdoptionReceipt:
    return await _runtime(request).accept_plan(user_id=user.id, plan_id=plan_id, version=command.version)


@router.post("/topics/{topic_id}/lessons", response_model=LessonLaunch, status_code=status.HTTP_201_CREATED)
async def start_lesson(
    request: Request,
    user: CurrentUser,
    topic_id: UUID,
    command: StartLessonCommand,
) -> LessonLaunch:
    return await _runtime(request).start_lesson(
        user_id=user.id,
        topic_id=topic_id,
        plan_item_id=command.plan_item_id,
        client_request_id=command.client_request_id,
    )


@router.post(
    "/topics/{topic_id}/studies",
    response_model=TopicStudyReceipt,
    status_code=status.HTTP_201_CREATED,
)
async def create_topic_study(
    request: Request,
    user: CurrentUser,
    topic_id: UUID,
    command: CreateTopicStudyCommand,
) -> TopicStudyReceipt:
    return await _runtime(request).create_topic_study(
        user_id=user.id,
        topic_id=topic_id,
        client_request_id=command.client_request_id,
    )


@router.delete("/topics/{topic_id}", response_model=SoftDeleteReceipt)
async def delete_topic(
    user: CurrentUser,
    session: DatabaseSession,
    topic_id: UUID,
) -> SoftDeleteReceipt:
    await set_topic_deleted(session=session, user_id=user.id, topic_id=topic_id, deleted=True)
    return SoftDeleteReceipt(id=topic_id, deleted=True)


@router.post("/topics/{topic_id}/restore", response_model=SoftDeleteReceipt)
async def restore_topic(
    user: CurrentUser,
    session: DatabaseSession,
    topic_id: UUID,
) -> SoftDeleteReceipt:
    await set_topic_deleted(session=session, user_id=user.id, topic_id=topic_id, deleted=False)
    return SoftDeleteReceipt(id=topic_id, deleted=False)


@router.get("/topics/{topic_id}", response_model=TopicDashboard)
async def topic_dashboard(
    user: CurrentUser,
    session: DatabaseSession,
    topic_id: UUID,
) -> TopicDashboard:
    return await get_topic_dashboard(session=session, user_id=user.id, topic_id=topic_id)
