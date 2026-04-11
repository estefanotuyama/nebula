from __future__ import annotations

import uuid

from sqlalchemy import Row, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import BadRequestError, NotFoundError
from app.folders.models import Folder
from app.studies.models import Study


def _item_count_subquery():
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
        .correlate(Folder)
        .scalar_subquery()
    )
    return (child_count + study_count).label("item_count")


async def list_folders(
    db: AsyncSession,
    parent_id: uuid.UUID | None,
) -> list[Row]:
    item_count = _item_count_subquery()
    stmt = select(Folder, item_count).where(
        Folder.parent_id == parent_id if parent_id else Folder.parent_id.is_(None)
    )
    result = await db.execute(stmt)
    return list(result.all())


async def create_folder(
    db: AsyncSession,
    name: str,
    parent_id: uuid.UUID | None,
) -> Row:
    if parent_id is not None:
        parent = await db.get(Folder, parent_id)
        if parent is None:
            raise BadRequestError(f"Parent folder not found: {parent_id}")

    folder = Folder(name=name, parent_id=parent_id)
    db.add(folder)
    await db.flush()
    return await _get_folder_with_count(db, folder.id)


async def update_folder(
    db: AsyncSession,
    folder_id: uuid.UUID,
    name: str,
) -> Row:
    folder = await db.get(Folder, folder_id)
    if folder is None:
        raise NotFoundError("Folder", str(folder_id))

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
) -> Row:
    item_count = _item_count_subquery()
    stmt = select(Folder, item_count).where(Folder.id == folder_id)
    result = await db.execute(stmt)
    row = result.one_or_none()
    if row is None:
        raise NotFoundError("Folder", str(folder_id))
    return row
