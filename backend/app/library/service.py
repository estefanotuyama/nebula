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
            # Every study the learner owns, topic-assigned included. Filtering to topic_id IS NULL
            # meant accepting a plan silently removed a study from the library, because adoption
            # reparents it (plans/service.py) -- so the list hid the studies the learner was most
            # actively working through.
            .where(
                Study.user_id == user_id,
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
