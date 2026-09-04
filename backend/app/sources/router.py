from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.dependencies import current_user
from app.core.models import User
from app.sources.schemas import SoftDeleteReceipt
from app.sources.service import set_source_deleted

router = APIRouter(prefix="/sources", tags=["sources"])
CurrentUser = Annotated[User, Depends(current_user)]
DatabaseSession = Annotated[AsyncSession, Depends(get_db)]


@router.delete("/{source_id}", response_model=SoftDeleteReceipt)
async def delete_source(user: CurrentUser, session: DatabaseSession, source_id: UUID) -> SoftDeleteReceipt:
    scope = await set_source_deleted(session=session, user_id=user.id, source_id=source_id, deleted=True)
    return SoftDeleteReceipt(id=source_id, deleted=True, scope=scope)


@router.post("/{source_id}/restore", response_model=SoftDeleteReceipt)
async def restore_source(user: CurrentUser, session: DatabaseSession, source_id: UUID) -> SoftDeleteReceipt:
    scope = await set_source_deleted(session=session, user_id=user.id, source_id=source_id, deleted=False)
    return SoftDeleteReceipt(id=source_id, deleted=False, scope=scope)
