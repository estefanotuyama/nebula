from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.folders import service
from app.folders.schemas import FolderCreate, FolderResponse, FolderUpdate

router = APIRouter()


def _to_response(row) -> FolderResponse:
    folder, item_count = row
    return FolderResponse(
        id=folder.id,
        name=folder.name,
        parent_id=folder.parent_id,
        item_count=item_count,
        created_at=folder.created_at,
        updated_at=folder.updated_at,
    )


@router.get("", response_model=list[FolderResponse])
async def list_folders(
    parent_id: uuid.UUID | None = None,
    db: AsyncSession = Depends(get_db),
) -> list[FolderResponse]:
    rows = await service.list_folders(db, parent_id)
    return [_to_response(row) for row in rows]


@router.post("", response_model=FolderResponse, status_code=status.HTTP_201_CREATED)
async def create_folder(
    body: FolderCreate,
    db: AsyncSession = Depends(get_db),
) -> FolderResponse:
    row = await service.create_folder(db, name=body.name, parent_id=body.parent_id)
    return _to_response(row)


@router.patch("/{folder_id}", response_model=FolderResponse)
async def update_folder(
    folder_id: uuid.UUID,
    body: FolderUpdate,
    db: AsyncSession = Depends(get_db),
) -> FolderResponse:
    row = await service.update_folder(db, folder_id=folder_id, name=body.name)
    return _to_response(row)


@router.delete("/{folder_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_folder(
    folder_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
) -> None:
    await service.delete_folder(db, folder_id=folder_id)
