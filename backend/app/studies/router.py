from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, Request, UploadFile, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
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
from app.sources.schemas import SoftDeleteReceipt as SourceDeleteReceipt
from app.sources.schemas import SourceUploadReceipt
from app.studies.schemas import (
    RenameStudyCommand,
    SoftDeleteReceipt,
    StudyRestore,
    StudyTitleReceipt,
)
from app.studies.service import set_study_deleted

router = APIRouter(prefix="/studies", tags=["studies"])
CurrentUser = Annotated[User, Depends(current_user)]
DatabaseSession = Annotated[AsyncSession, Depends(get_db)]


def _runtime(request: Request) -> RunRuntime:
    return request.app.state.runtime


@router.post("", response_model=StudyRestore, status_code=status.HTTP_201_CREATED)
async def create_study(
    request: Request,
    user: CurrentUser,
    message: Annotated[str | None, Form()] = None,
    file: Annotated[UploadFile | None, File()] = None,
) -> StudyRestore:
    has_message = message is not None and message.strip() != ""
    if file is not None:
        content = await file.read()
        if not content:
            raise BadRequestError("the uploaded source is empty")
        return await _runtime(request).create_study_with_source(
            user_id=user.id,
            message=message if has_message else None,
            filename=file.filename or "source",
            content=content,
        )
    if not has_message:
        raise BadRequestError("at least one of message or file is required")
    assert message is not None
    return await _runtime(request).create_study(user_id=user.id, message=message)


@router.post(
    "/{study_id}/sources",
    response_model=SourceUploadReceipt,
    status_code=status.HTTP_202_ACCEPTED,
)
async def attach_source(
    request: Request,
    user: CurrentUser,
    study_id: UUID,
    file: Annotated[UploadFile, File()],
) -> SourceUploadReceipt:
    content = await file.read()
    if not content:
        raise BadRequestError("the uploaded source is empty")
    return await _runtime(request).attach_source(
        user_id=user.id,
        study_id=study_id,
        filename=file.filename or "source",
        content=content,
    )


@router.delete("/{study_id}/sources/{source_id}", response_model=SourceDeleteReceipt)
async def remove_source(
    request: Request,
    user: CurrentUser,
    study_id: UUID,
    source_id: UUID,
) -> SourceDeleteReceipt:
    return await _runtime(request).remove_source(
        user_id=user.id,
        study_id=study_id,
        source_id=source_id,
    )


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


@router.patch("/{study_id}", response_model=StudyTitleReceipt)
async def rename_study(
    request: Request,
    user: CurrentUser,
    study_id: UUID,
    command: RenameStudyCommand,
) -> StudyTitleReceipt:
    return await _runtime(request).rename_study(
        user_id=user.id,
        study_id=study_id,
        title=command.title,
    )


@router.delete("/{study_id}", response_model=SoftDeleteReceipt)
async def delete_study(user: CurrentUser, session: DatabaseSession, study_id: UUID) -> SoftDeleteReceipt:
    await set_study_deleted(session=session, user_id=user.id, study_id=study_id, deleted=True)
    return SoftDeleteReceipt(id=study_id, deleted=True)


@router.post("/{study_id}/restore", response_model=SoftDeleteReceipt)
async def undelete_study(user: CurrentUser, session: DatabaseSession, study_id: UUID) -> SoftDeleteReceipt:
    await set_study_deleted(session=session, user_id=user.id, study_id=study_id, deleted=False)
    return SoftDeleteReceipt(id=study_id, deleted=False)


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
