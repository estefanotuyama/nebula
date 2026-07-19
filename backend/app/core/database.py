from collections.abc import AsyncIterator
from importlib import import_module

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase

from app.core.config import settings

engine = create_async_engine(settings.database_url, pool_pre_ping=True)
async_session = async_sessionmaker(engine, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


async def get_db() -> AsyncIterator[AsyncSession]:
    async with async_session() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise


def load_model_metadata() -> None:
    for module_name in (
        "app.canvas.models",
        "app.core.models",
        "app.memory.models",
        "app.plans.models",
        "app.runs.models",
        "app.sources.models",
        "app.studies.models",
        "app.topics.models",
    ):
        import_module(module_name)


load_model_metadata()
