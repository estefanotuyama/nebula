from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, Request, UploadFile, status

from app.core.dependencies import current_user
from app.core.exceptions import BadRequestError
from app.core.models import User
from app.runs.runtime import RunRuntime
from app.runs.schemas import (
    InteractionReceipt,
    MessageReceipt,
    SendMessageCommand,
    SubmitInteractionCommand,
)
from app.studies.schemas import StudyRestore

router = APIRouter(prefix="/studies", tags=["studies"])
CurrentUser = Annotated[User, Depends(current_user)]


def _runtime(request: Request) -> RunRuntime:
    return request.app.state.runtime


@router.post("", response_model=StudyRestore, status_code=status.HTTP_201_CREATED)
async def create_study(
    request: Request,
    user: CurrentUser,
    message: Annotated[str | None, Form()] = None,
    file: Annotated[UploadFile | None, File()] = None,
) -> StudyRestore:
    if file is not None:
        raise BadRequestError("Source uploads are not available until Phase 11")
    if message is None or not message.strip():
        raise BadRequestError("at least one of message or file is required")
    return await _runtime(request).create_study(user_id=user.id, message=message)


@router.get("/{study_id}", response_model=StudyRestore)
async def restore_study(request: Request, user: CurrentUser, study_id: UUID) -> StudyRestore:
    return await _runtime(request).restore(user_id=user.id, study_id=study_id)


@router.post(
    "/{study_id}/messages",
    response_model=MessageReceipt,
    status_code=status.HTTP_202_ACCEPTED,
)
async def send_message(
    request: Request,
    user: CurrentUser,
    study_id: UUID,
    command: SendMessageCommand,
) -> MessageReceipt:
    return await _runtime(request).send_message(
        user_id=user.id,
        study_id=study_id,
        command=command,
    )


@router.post("/{study_id}/interactions", response_model=InteractionReceipt)
async def submit_interaction(
    request: Request,
    user: CurrentUser,
    study_id: UUID,
    command: SubmitInteractionCommand,
) -> InteractionReceipt:
    return await _runtime(request).submit_interaction(
        user_id=user.id,
        study_id=study_id,
        command=command,
    )
