from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.studies import service
from app.studies.schemas import StudyDetail, StudyListItem

router = APIRouter()


@router.get("", response_model=list[StudyListItem])
async def list_studies(
    folder_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
) -> list[StudyListItem]:
    return await service.list_studies(db, folder_id)


@router.get("/{study_id}", response_model=StudyDetail)
async def get_study(
    study_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
) -> StudyDetail:
    return await service.get_study(db, study_id)
