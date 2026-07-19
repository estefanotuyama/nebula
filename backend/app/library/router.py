from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.dependencies import current_user
from app.core.models import User
from app.library.schemas import LibraryResponse
from app.library.service import get_library

router = APIRouter(tags=["library"])
CurrentUser = Annotated[User, Depends(current_user)]
DatabaseSession = Annotated[AsyncSession, Depends(get_db)]


@router.get("/library", response_model=LibraryResponse)
async def library(user: CurrentUser, session: DatabaseSession) -> LibraryResponse:
    return await get_library(session=session, user_id=user.id)
