from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.library.schemas import LibraryResponse, LibraryStudyView, LibraryTopicView
from app.studies.models import Study
from app.topics.models import Topic


async def get_library(*, session: AsyncSession, user_id: UUID) -> LibraryResponse:
    topic_rows = (
        await session.scalars(
            select(Topic)
            .where(Topic.user_id == user_id, Topic.deleted_at.is_(None))
            .order_by(Topic.name, Topic.id)
        )
    ).all()
    study_rows = (
        await session.scalars(
            select(Study)
            .where(
                Study.user_id == user_id,
                Study.topic_id.is_(None),
                Study.deleted_at.is_(None),
            )
            .order_by(Study.last_activity_at.desc(), Study.id)
        )
    ).all()

    return LibraryResponse(
        topics=tuple(LibraryTopicView(id=row.id, name=row.name, goal=row.goal) for row in topic_rows),
        studies=tuple(
            LibraryStudyView(
                id=row.id,
                title=row.title,
                language=row.language,
                last_activity_at=row.last_activity_at,
            )
            for row in study_rows
        ),
    )
