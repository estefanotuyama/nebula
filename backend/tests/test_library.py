from datetime import UTC, datetime, timedelta

from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.models import User
from app.library.schemas import LibraryResponse, LibraryStudyView, LibraryTopicView
from app.studies.models import Study
from app.topics.models import Topic


async def test_library_returns_active_topics_and_every_live_study_by_recency(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    user = await db_session.scalar(select(User))
    assert user is not None
    user_id = user.id

    now = datetime.now(UTC)
    active_topic = Topic(user_id=user_id, name="Algorithms", goal="Learn graphs")
    deleted_topic = Topic(
        user_id=user_id,
        name="Deleted topic",
        goal="Do not return",
        deleted_at=now,
    )
    db_session.add_all([active_topic, deleted_topic])
    await db_session.flush()
    active_topic_id = active_topic.id

    older_study = Study(
        user_id=user_id,
        title="Older standalone",
        language="en",
        canvas_version=0,
        last_activity_at=now - timedelta(days=1),
    )
    newer_study = Study(
        user_id=user_id,
        title="Newer standalone",
        language="en",
        canvas_version=0,
        last_activity_at=now,
    )
    topic_study = Study(
        user_id=user_id,
        topic_id=active_topic_id,
        title="Topic study",
        language="en",
        canvas_version=0,
        last_activity_at=now,
    )
    deleted_study = Study(
        user_id=user_id,
        title="Deleted standalone",
        language="en",
        canvas_version=0,
        last_activity_at=now,
        deleted_at=now,
    )
    db_session.add_all([older_study, newer_study, topic_study, deleted_study])
    await db_session.flush()
    # topic_study is listed, not filtered: adoption reparents a study (plans/service.py), so a
    # library that omitted topic-owned rows made the study a learner had just accepted a plan for
    # vanish from the rail. It ties with newer_study on last_activity_at, and the query breaks ties
    # by id, so its position here is deterministic rather than incidental.
    ordered_newest = sorted((newer_study, topic_study), key=lambda study: study.id)
    expected = LibraryResponse(
        topics=(LibraryTopicView(id=active_topic.id, name=active_topic.name, goal=active_topic.goal),),
        studies=(
            *(
                LibraryStudyView(
                    id=study.id,
                    title=study.title,
                    language=study.language,
                    last_activity_at=study.last_activity_at,
                )
                for study in ordered_newest
            ),
            LibraryStudyView(
                id=older_study.id,
                title=older_study.title,
                language=older_study.language,
                last_activity_at=older_study.last_activity_at,
            ),
        ),
    ).model_dump(mode="json")
    await db_session.commit()

    response = await client.get("/library")

    assert response.status_code == 200
    assert response.json() == expected
