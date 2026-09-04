from datetime import UTC, datetime

from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.models import User
from app.runs.models import RunEvent
from app.sources.models import Source
from app.studies.models import Study
from app.topics.models import Topic


async def _current_user_id(db_session: AsyncSession) -> object:
    user = await db_session.scalar(select(User))
    assert user is not None
    return user.id


async def test_study_soft_delete_hides_from_library_and_restore_returns_it(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    user_id = await _current_user_id(db_session)
    study = Study(
        user_id=user_id,
        title="Standalone",
        language="en",
        canvas_version=0,
        last_activity_at=datetime.now(UTC),
    )
    db_session.add(study)
    await db_session.flush()
    study_uuid = study.id
    study_id = str(study_uuid)
    await db_session.commit()

    assert len((await client.get("/library")).json()["studies"]) == 1

    deleted = await client.delete(f"/studies/{study_id}")
    assert deleted.status_code == 200
    assert deleted.json() == {"id": study_id, "deleted": True}
    assert (await client.get("/library")).json()["studies"] == []

    assert (await client.delete(f"/studies/{study_id}")).status_code == 200

    restored = await client.post(f"/studies/{study_id}/restore")
    assert restored.status_code == 200
    assert restored.json() == {"id": study_id, "deleted": False}
    assert len((await client.get("/library")).json()["studies"]) == 1


async def test_topic_soft_delete_hides_from_library_and_keeps_children(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    user_id = await _current_user_id(db_session)
    topic = Topic(user_id=user_id, name="Graphs", goal="Understand graphs")
    db_session.add(topic)
    await db_session.flush()
    topic_id = str(topic.id)
    child = Study(
        user_id=user_id,
        topic_id=topic.id,
        title="Lesson",
        language="en",
        canvas_version=0,
        last_activity_at=datetime.now(UTC),
    )
    db_session.add(child)
    await db_session.flush()
    child_id = str(child.id)
    await db_session.commit()

    assert (await client.delete(f"/topics/{topic_id}")).status_code == 200
    assert (await client.get("/library")).json()["topics"] == []
    assert (await client.get(f"/studies/{child_id}")).status_code == 200

    assert (await client.post(f"/topics/{topic_id}/restore")).status_code == 200
    restored_topics = (await client.get("/library")).json()["topics"]
    assert [topic_view["id"] for topic_view in restored_topics] == [topic_id]


async def test_deleted_topic_dashboard_is_not_found(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    user_id = await _current_user_id(db_session)
    topic = Topic(user_id=user_id, name="Graphs", goal="Understand graphs")
    db_session.add(topic)
    await db_session.flush()
    topic_id = str(topic.id)
    await db_session.commit()

    assert (await client.delete(f"/topics/{topic_id}")).status_code == 200
    assert (await client.get(f"/topics/{topic_id}")).status_code == 404


async def test_source_soft_delete_filters_from_study_restore(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    user_id = await _current_user_id(db_session)
    study = Study(
        user_id=user_id,
        title="With source",
        language="en",
        canvas_version=0,
        last_activity_at=datetime.now(UTC),
    )
    db_session.add(study)
    await db_session.flush()
    study_id = str(study.id)
    source = Source(
        user_id=user_id,
        study_id=study.id,
        filename="deck.pdf",
        storage_key="var/assets/deck.pdf",
        mime="application/pdf",
        bytes=10,
        content_hash="hash",
        status="ready",
        page_count=3,
    )
    db_session.add(source)
    await db_session.flush()
    source_id = str(source.id)
    await db_session.commit()

    assert len((await client.get(f"/studies/{study_id}")).json()["sources"]) == 1
    deleted = await client.delete(f"/sources/{source_id}")
    assert deleted.status_code == 200
    assert deleted.json() == {"id": source_id, "deleted": True, "scope": "study"}
    assert (await client.get(f"/studies/{study_id}")).json()["sources"] == []

    restored = await client.post(f"/sources/{source_id}/restore")
    assert restored.status_code == 200
    assert restored.json() == {"id": source_id, "deleted": False, "scope": "study"}
    assert len((await client.get(f"/studies/{study_id}")).json()["sources"]) == 1


async def test_study_source_removal_is_scoped_and_streamed(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    user_id = await _current_user_id(db_session)
    study = Study(
        user_id=user_id,
        title="With source",
        language="en",
        canvas_version=0,
        last_activity_at=datetime.now(UTC),
    )
    db_session.add(study)
    await db_session.flush()
    source = Source(
        user_id=user_id,
        study_id=study.id,
        filename="deck.pdf",
        storage_key="var/assets/deck.pdf",
        mime="application/pdf",
        bytes=10,
        content_hash="hash",
        status="ready",
        page_count=3,
    )
    db_session.add(source)
    await db_session.flush()
    study_uuid = study.id
    study_id = str(study_uuid)
    source_id = str(source.id)
    await db_session.commit()

    removed = await client.delete(f"/studies/{study_id}/sources/{source_id}")

    assert removed.status_code == 200
    assert removed.json() == {"id": source_id, "deleted": True, "scope": "study"}
    assert (await client.get(f"/studies/{study_id}")).json()["sources"] == []
    event = await db_session.scalar(
        select(RunEvent).where(RunEvent.study_id == study_uuid, RunEvent.kind == "source.removed")
    )
    assert event is not None
    assert event.payload == {"source_id": source_id, "scope": "study"}


async def test_study_source_removal_rejects_another_users_source(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    user_id = await _current_user_id(db_session)
    study = Study(
        user_id=user_id,
        title="Owned study",
        language="en",
        canvas_version=0,
        last_activity_at=datetime.now(UTC),
    )
    other = User()
    db_session.add_all([study, other])
    await db_session.flush()
    foreign_study = Study(
        user_id=other.id,
        title="Foreign study",
        language="en",
        canvas_version=0,
        last_activity_at=datetime.now(UTC),
    )
    db_session.add(foreign_study)
    await db_session.flush()
    source = Source(
        user_id=other.id,
        study_id=foreign_study.id,
        filename="private.pdf",
        storage_key="var/assets/private.pdf",
        mime="application/pdf",
        bytes=10,
        content_hash="private",
        status="ready",
        page_count=1,
    )
    db_session.add(source)
    await db_session.flush()
    study_id = study.id
    source_id = source.id
    await db_session.commit()

    response = await client.delete(f"/studies/{study_id}/sources/{source_id}")

    assert response.status_code == 404


async def test_delete_missing_study_is_not_found(client: AsyncClient) -> None:
    response = await client.delete("/studies/00000000-0000-0000-0000-000000000000")
    assert response.status_code == 404
