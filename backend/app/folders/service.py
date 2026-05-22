from __future__ import annotations

import uuid

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import BadRequestError, NotFoundError
from app.folders.models import Folder
from app.folders.schemas import FolderResponse
from app.studies.models import Study


def _subfolder_count_subquery():
    """Scalar subquery: number of direct subfolders of each Folder."""
    child = Folder.__table__.alias("subfolder_count_child")
    return (
        select(func.count())
        .select_from(child)
        .where(child.c.parent_id == Folder.id)
        .correlate(Folder)
        .scalar_subquery()
        .label("subfolder_count")
    )


def _descendant_study_count_subquery():
    """Scalar subquery: number of non-failed studies anywhere under each Folder
    (recursively — including studies in nested subfolders, not just direct
    children).

    Implemented via a recursive CTE that materialises every
    (root_id, descendant_id) pair across the full forest, then correlates
    `root_id` to the outer Folder.id.
    """
    folder_t = Folder.__table__
    anchor = folder_t.alias("desc_anchor")
    tree = select(
        anchor.c.id.label("root_id"),
        anchor.c.id.label("descendant_id"),
    ).cte(name="folder_descendants", recursive=True)
    child = folder_t.alias("desc_child")
    tree = tree.union_all(
        select(
            tree.c.root_id,
            child.c.id.label("descendant_id"),
        ).where(child.c.parent_id == tree.c.descendant_id)
    )
    return (
        select(func.count(Study.id))
        .select_from(tree)
        .join(Study, Study.folder_id == tree.c.descendant_id)
        .where(tree.c.root_id == Folder.id)
        .where(Study.status != "failed")
        .correlate(Folder)
        .scalar_subquery()
        .label("study_count")
    )


def _to_response(
    folder: Folder,
    study_count: int,
    subfolder_count: int,
) -> FolderResponse:
    return FolderResponse(
        id=folder.id,
        name=folder.name,
        parent_id=folder.parent_id,
        study_count=study_count,
        subfolder_count=subfolder_count,
        created_at=folder.created_at,
        updated_at=folder.updated_at,
    )


async def list_folders(
    db: AsyncSession,
    parent_id: uuid.UUID | None,
) -> list[FolderResponse]:
    study_count = _descendant_study_count_subquery()
    subfolder_count = _subfolder_count_subquery()
    stmt = select(Folder, study_count, subfolder_count).where(
        Folder.parent_id == parent_id if parent_id else Folder.parent_id.is_(None)
    )
    result = await db.execute(stmt)
    return [_to_response(folder, sc, fc) for folder, sc, fc in result.all()]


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
    study_count = _descendant_study_count_subquery()
    subfolder_count = _subfolder_count_subquery()
    stmt = select(Folder, study_count, subfolder_count).where(Folder.id == folder_id)
    result = await db.execute(stmt)
    row = result.one_or_none()
    if row is None:
        raise NotFoundError("Folder", str(folder_id))
    folder, sc, fc = row
    return _to_response(folder, sc, fc)
