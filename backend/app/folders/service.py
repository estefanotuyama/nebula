from __future__ import annotations

import uuid

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import BadRequestError, NotFoundError
from app.folders.models import Folder
from app.folders.schemas import FolderResponse
from app.studies.models import Study


def _item_count_subquery():
    """Subquery that counts children folders AND studies under each folder."""
    child_folders = Folder.__table__.alias("child_folders")
    child_count = (
        select(func.count())
        .select_from(child_folders)
        .where(child_folders.c.parent_id == Folder.id)
        .correlate(Folder)
        .scalar_subquery()
    )
    study_count = (
        select(func.count())
        .select_from(Study)
        .where(Study.folder_id == Folder.id)
        .where(Study.status != "failed")
        .correlate(Folder)
        .scalar_subquery()
    )
    return (child_count + study_count).label("item_count")


def _to_response(folder: Folder, item_count: int) -> FolderResponse:
    return FolderResponse(
        id=folder.id,
        name=folder.name,
        parent_id=folder.parent_id,
        item_count=item_count,
        created_at=folder.created_at,
        updated_at=folder.updated_at,
    )


async def list_folders(
    db: AsyncSession,
    parent_id: uuid.UUID | None,
) -> list[FolderResponse]:
    item_count = _item_count_subquery()
    stmt = select(Folder, item_count).where(
        Folder.parent_id == parent_id if parent_id else Folder.parent_id.is_(None)
    )
    result = await db.execute(stmt)
    return [_to_response(folder, count) for folder, count in result.all()]


async def _check_name_unique(
    db: AsyncSession,
    name: str,
    parent_id: uuid.UUID | None,
    exclude_id: uuid.UUID | None = None,
) -> None:
    stmt = select(Folder).where(
        Folder.name == name,
        Folder.parent_id == parent_id if parent_id else Folder.parent_id.is_(None),
    )
    if exclude_id is not None:
        stmt = stmt.where(Folder.id != exclude_id)
    result = await db.execute(stmt)
    if result.scalar_one_or_none() is not None:
        raise BadRequestError("A folder with this name already exists")


async def create_folder(
    db: AsyncSession,
    name: str,
    parent_id: uuid.UUID | None,
) -> FolderResponse:
    if parent_id is not None:
        parent = await db.get(Folder, parent_id)
        if parent is None:
            raise BadRequestError(f"Parent folder not found: {parent_id}")

    await _check_name_unique(db, name, parent_id)

    folder = Folder(name=name, parent_id=parent_id)
    db.add(folder)
    await db.flush()
    return await _get_folder_with_count(db, folder.id)


async def update_folder(
    db: AsyncSession,
    folder_id: uuid.UUID,
    name: str,
) -> FolderResponse:
    folder = await db.get(Folder, folder_id)
    if folder is None:
        raise NotFoundError("Folder", str(folder_id))

    await _check_name_unique(db, name, folder.parent_id, exclude_id=folder_id)

    folder.name = name
    await db.flush()
    return await _get_folder_with_count(db, folder_id)


async def delete_folder(
    db: AsyncSession,
    folder_id: uuid.UUID,
) -> None:
    folder = await db.get(Folder, folder_id)
    if folder is None:
        raise NotFoundError("Folder", str(folder_id))

    await db.delete(folder)
    await db.flush()


async def _get_folder_with_count(
    db: AsyncSession,
    folder_id: uuid.UUID,
) -> FolderResponse:
    item_count = _item_count_subquery()
    stmt = select(Folder, item_count).where(Folder.id == folder_id)
    result = await db.execute(stmt)
    row = result.one_or_none()
    if row is None:
        raise NotFoundError("Folder", str(folder_id))
    folder, count = row
    return _to_response(folder, count)
