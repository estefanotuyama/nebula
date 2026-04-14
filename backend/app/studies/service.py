from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import NotFoundError
from app.folders.models import Folder
from app.studies.models import Study
from app.studies.schemas import (
    FolderPathItem,
    StudyCreateResponse,
    StudyDetail,
    StudyListItem,
)


async def list_studies(
    db: AsyncSession,
    folder_id: uuid.UUID,
) -> list[StudyListItem]:
    folder = await db.get(Folder, folder_id)
    if folder is None:
        raise NotFoundError("Folder", str(folder_id))

    stmt = (
        select(Study)
        .where(Study.folder_id == folder_id)
        .where(Study.status != "failed")
        .order_by(Study.created_at.desc())
    )
    result = await db.execute(stmt)
    return [StudyListItem.model_validate(study) for study in result.scalars().all()]


async def get_study(
    db: AsyncSession,
    study_id: uuid.UUID,
) -> StudyDetail:
    study = await db.get(Study, study_id)
    if study is None:
        raise NotFoundError("Study", str(study_id))

    detail = StudyDetail.model_validate(study)
    if study.status == "processing":
        detail.blocks = None
    return detail


async def get_folder_path(
    db: AsyncSession,
    study_id: uuid.UUID,
) -> list[FolderPathItem]:
    """Recursively fetch the folder hierarchy for a study.

    Walks up from the study's folder to root, building the path in order.
    """
    study = await db.get(Study, study_id)
    if study is None:
        raise NotFoundError("Study", str(study_id))

    if study.folder_id is None:
        return []

    path: list[FolderPathItem] = []
    current_folder_id = study.folder_id

    while current_folder_id is not None:
        folder = await db.get(Folder, current_folder_id)
        if folder is None:
            break
        path.insert(0, FolderPathItem(id=folder.id, name=folder.name))
        current_folder_id = folder.parent_id

    return path


async def create_study(
    db: AsyncSession,
    folder_id: uuid.UUID | None,
    language: str,
    file_content: bytes,
    filename: str,
) -> StudyCreateResponse:
    study = Study(
        id=uuid.uuid4(),
        folder_id=folder_id,
        language=language,
        source_filename=filename,
        source_file_url="",
        status="processing",
    )
    db.add(study)
    await db.flush()

    from app.core import supabase

    file_url = await supabase.upload_file(file_content, filename, study.id)
    study.source_file_url = file_url

    return StudyCreateResponse(study_id=study.id, status=study.status)
