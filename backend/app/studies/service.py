from __future__ import annotations

import json
import logging
import uuid

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import BadRequestError, ConflictError, NotFoundError
from app.folders.models import Folder
from app.studies.models import Study
from app.studies.schemas import (
    FolderPathItem,
    StudyCreateResponse,
    StudyDetail,
    StudyFromTopicCreate,
    StudyListItem,
    StudyUpdate,
)

logger = logging.getLogger(__name__)


async def fail_stale_processing_studies(db: AsyncSession) -> int:
    """Mark any study stuck in 'processing' as 'failed'. Returns the count.

    Called once at startup. The generation event bus lives in process memory,
    so a study still 'processing' after a restart/crash has no pipeline behind
    it — it would otherwise spin forever. Flipping it to 'failed' lets the user
    retry instead of staring at a dead loader.
    """
    result = await db.execute(update(Study).where(Study.status == "processing").values(status="failed"))
    return result.rowcount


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


async def list_recent_studies(
    db: AsyncSession,
    limit: int,
) -> list[StudyListItem]:
    """Most-recently-updated ready studies across all folders.

    Used by the Library's "Continue studying" card. Skips non-ready studies so
    the card never points to in-progress or failed content.
    """
    stmt = select(Study).where(Study.status == "ready").order_by(Study.updated_at.desc()).limit(limit)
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


async def update_study(
    db: AsyncSession,
    study_id: uuid.UUID,
    data: StudyUpdate,
) -> StudyDetail:
    study = await db.get(Study, study_id)
    if study is None:
        raise NotFoundError("Study", str(study_id))

    if data.title is not None:
        study.title = data.title
    if data.language is not None:
        study.language = data.language
    if data.folder_id is not None:
        folder = await db.get(Folder, data.folder_id)
        if folder is None:
            raise NotFoundError("Folder", str(data.folder_id))
        study.folder_id = data.folder_id

    await db.flush()
    await db.refresh(study)
    return StudyDetail.model_validate(study)


async def delete_study(
    db: AsyncSession,
    study_id: uuid.UUID,
) -> None:
    study = await db.get(Study, study_id)
    if study is None:
        raise NotFoundError("Study", str(study_id))

    from app.core import supabase

    if study.source_filename:
        try:
            await supabase.delete_file(study_id, study.source_filename)
        except Exception:
            logger.warning("Failed to delete storage file for study %s", study_id, exc_info=True)

    # Extracted slide images live under studies/{id}/images/ — best-effort so a
    # storage hiccup never blocks the DB delete.
    try:
        await supabase.delete_study_images(study_id)
    except Exception:
        logger.warning("Failed to delete storage images for study %s", study_id, exc_info=True)

    await db.delete(study)
    await db.flush()


async def create_study(
    db: AsyncSession,
    folder_id: uuid.UUID | None,
    language: str,
    file_content: bytes,
    filename: str,
) -> StudyCreateResponse:
    if folder_id is not None:
        folder = await db.get(Folder, folder_id)
        if folder is None:
            raise NotFoundError("Folder", str(folder_id))

    study = Study(
        id=uuid.uuid4(),
        folder_id=folder_id,
        language=language,
        source_filename=filename,
        source_file_url="",
        source_type="file",
        status="processing",
    )
    db.add(study)
    # Flush before uploading so DB errors (integrity, constraints) surface
    # *before* we write the file — a failed flush rolls back with no orphan.
    await db.flush()

    from app.core import supabase

    file_url = await supabase.upload_file(file_content, filename, study.id)
    study.source_file_url = file_url

    return StudyCreateResponse(study_id=study.id, status=study.status)


async def retry_study(
    db: AsyncSession,
    study_id: uuid.UUID,
) -> StudyCreateResponse:
    """Reset a failed study to ``processing`` so the SSE stream re-runs the pipeline.

    The pipeline restarts when a client subscribes to ``/studies/{id}/stream``
    and finds ``status == "processing"`` with no live publisher; no extra task
    wiring is needed here.
    """
    study = await db.get(Study, study_id)
    if study is None:
        raise NotFoundError("Study", str(study_id))

    if study.status != "failed":
        raise ConflictError(f"Study cannot be retried from status '{study.status}'")

    study.status = "processing"
    study.generated_at = None
    await db.flush()

    return StudyCreateResponse(study_id=study.id, status=study.status)


async def create_study_from_topic(
    db: AsyncSession,
    data: StudyFromTopicCreate,
) -> StudyCreateResponse:
    if not data.transcript:
        raise BadRequestError("Transcript is required")

    if not any(message.role == "user" for message in data.transcript):
        raise BadRequestError("Transcript must include at least one user message")

    if data.folder_id is not None:
        folder = await db.get(Folder, data.folder_id)
        if folder is None:
            raise NotFoundError("Folder", str(data.folder_id))

    transcript = [message.model_dump(mode="json") for message in data.transcript if message.content.strip()]
    if not any(message["role"] == "user" for message in transcript):
        raise BadRequestError("Transcript must include at least one user message")

    outline_payload = data.outline.model_dump(mode="json") if data.outline is not None else None

    study = Study(
        id=uuid.uuid4(),
        folder_id=data.folder_id,
        language=data.language,
        source_type="topic",
        source_filename=None,
        source_file_url=None,
        source_text=json.dumps(transcript),
        source_outline=outline_payload,
        status="processing",
    )
    db.add(study)
    await db.flush()

    return StudyCreateResponse(study_id=study.id, status=study.status)
