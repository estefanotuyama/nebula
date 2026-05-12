from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, UploadFile
from sqlalchemy.ext.asyncio import AsyncSession
from sse_starlette.sse import EventSourceResponse
from starlette.requests import Request

from app.core.database import get_db
from app.core.exceptions import (
    BadRequestError,
    FileTooLargeError,
    UnsupportedFileTypeError,
)
from app.studies import service
from app.studies.schemas import (
    FolderPathItem,
    StudyCreateResponse,
    StudyDetail,
    StudyFromTopicCreate,
    StudyListItem,
    StudyUpdate,
)
from app.studies.stream import study_stream

router = APIRouter()

ALLOWED_EXTENSIONS = {".pptx", ".pdf"}
MAX_FILE_SIZE_MB = 50
MAX_FILE_SIZE_BYTES = MAX_FILE_SIZE_MB * 1024 * 1024


def validate_file(file: UploadFile) -> bytes:
    """Validate file extension is PPTX or PDF.

    :raises UnsupportedFileTypeError: If extension not allowed.
    """
    filename = file.filename or "" if hasattr(file, "filename") else getattr(file, "filename", "")

    ext = "." + filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if ext not in ALLOWED_EXTENSIONS:
        raise UnsupportedFileTypeError()

    return file


@router.get("", response_model=list[StudyListItem])
async def list_studies(
    folder_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
) -> list[StudyListItem]:
    return await service.list_studies(db, folder_id)


@router.get("/recent", response_model=list[StudyListItem])
async def list_recent_studies(
    limit: int = 1,
    db: AsyncSession = Depends(get_db),
) -> list[StudyListItem]:
    if limit < 1 or limit > 20:
        raise BadRequestError("limit must be between 1 and 20")
    return await service.list_recent_studies(db, limit)


@router.get("/{study_id}/stream")
async def stream_study(study_id: uuid.UUID, request: Request):
    return EventSourceResponse(study_stream(study_id, request))


@router.post("/{study_id}/retry", response_model=StudyCreateResponse)
async def retry_study(
    study_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
) -> StudyCreateResponse:
    return await service.retry_study(db, study_id)


@router.post(
    "/from-topic",
    response_model=StudyCreateResponse,
    status_code=201,
)
async def create_study_from_topic(
    body: StudyFromTopicCreate,
    db: AsyncSession = Depends(get_db),
) -> StudyCreateResponse:
    return await service.create_study_from_topic(db, body)


@router.get("/{study_id}", response_model=StudyDetail)
async def get_study(
    study_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
) -> StudyDetail:
    return await service.get_study(db, study_id)


@router.patch("/{study_id}", response_model=StudyDetail)
async def update_study(
    study_id: uuid.UUID,
    data: StudyUpdate,
    db: AsyncSession = Depends(get_db),
) -> StudyDetail:
    return await service.update_study(db, study_id, data)


@router.delete("/{study_id}", status_code=204)
async def delete_study(
    study_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
) -> None:
    await service.delete_study(db, study_id)


@router.get("/{study_id}/path", response_model=list[FolderPathItem])
async def get_study_folder_path(
    study_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
) -> list[FolderPathItem]:
    return await service.get_folder_path(db, study_id)


@router.post(
    "",
    response_model=StudyCreateResponse,
    status_code=201,
)
async def create_study(
    folder_id: uuid.UUID | None = None,
    language: str = "en",
    file: UploadFile | None = None,
    db: AsyncSession = Depends(get_db),
) -> StudyCreateResponse:
    if file is None:
        raise BadRequestError("File is required")

    content = await file.read()

    if len(content) > MAX_FILE_SIZE_BYTES:
        raise FileTooLargeError(MAX_FILE_SIZE_MB)

    ext = "." + (file.filename or "").rsplit(".", 1)[-1].lower() if "." in (file.filename or "") else ""
    if ext not in ALLOWED_EXTENSIONS:
        raise UnsupportedFileTypeError()

    return await service.create_study(
        db=db,
        folder_id=folder_id,
        language=language,
        file_content=content,
        filename=file.filename or "untitled",
    )
