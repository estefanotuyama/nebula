from typing import Annotated

from fastapi import Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import async_session, get_db
from app.core.models import User


async def get_or_create_current_user(session: AsyncSession) -> User:
    user = await session.scalar(select(User).order_by(User.created_at, User.id).limit(1))
    if user is None:
        user = User()
        session.add(user)
        await session.flush()
    return user


async def ensure_current_user() -> None:
    async with async_session() as session:
        await get_or_create_current_user(session)
        await session.commit()


async def current_user(session: Annotated[AsyncSession, Depends(get_db)]) -> User:
    user = await get_or_create_current_user(session)
    await session.commit()
    return user
