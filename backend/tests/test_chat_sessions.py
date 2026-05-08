import uuid

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.chat.models import ChatSession
from app.studies.models import Study


@pytest.fixture
async def ready_study(db_session: AsyncSession) -> Study:
    study = Study(
        title="Lecture 1",
        summary="Intro to testing",
        status="ready",
        language="en",
        total_slides=10,
        blocks=[{"id": "block-1", "type": "quiz", "content": "Hello"}],
    )
    db_session.add(study)
    await db_session.flush()
    return study


async def test_list_chat_sessions_empty(client: AsyncClient, ready_study: Study):
    response = await client.get(f"/studies/{ready_study.id}/chat-sessions")

    assert response.status_code == 200
    assert response.json() == []


async def test_create_chat_session_defaults_title(
    client: AsyncClient, ready_study: Study
):
    response = await client.post(
        f"/studies/{ready_study.id}/chat-sessions",
        json={"block_context": {"id": "block-1", "type": "quiz"}},
    )

    assert response.status_code == 201
    data = response.json()
    assert data["study_id"] == str(ready_study.id)
    assert data["title"] == "About quiz"
    assert data["block_context"] == {"id": "block-1", "type": "quiz"}
    assert data["messages"] == []


async def test_list_chat_sessions_orders_by_recent_update(
    client: AsyncClient, ready_study: Study
):
    first = await client.post(
        f"/studies/{ready_study.id}/chat-sessions",
        json={"title": "First"},
    )
    second = await client.post(
        f"/studies/{ready_study.id}/chat-sessions",
        json={"title": "Second"},
    )
    # Bump first session's updated_at so it becomes the most recently updated
    await client.patch(
        f"/studies/{ready_study.id}/chat-sessions/{first.json()['id']}",
        json={"title": "First (updated)"},
    )

    response = await client.get(f"/studies/{ready_study.id}/chat-sessions")

    assert response.status_code == 200
    assert [item["id"] for item in response.json()] == [
        first.json()["id"],
        second.json()["id"],
    ]


async def test_update_chat_session_title_and_messages(
    client: AsyncClient, ready_study: Study
):
    created = await client.post(
        f"/studies/{ready_study.id}/chat-sessions",
        json={"title": "Tutor"},
    )
    session_id = created.json()["id"]

    response = await client.patch(
        f"/studies/{ready_study.id}/chat-sessions/{session_id}",
        json={
            "title": "Index questions",
            "messages": [
                {"role": "user", "content": "What is an index?"},
                {"role": "assistant", "content": "A lookup structure."},
            ],
        },
    )

    assert response.status_code == 200
    data = response.json()
    assert data["title"] == "Index questions"
    assert data["messages"][1]["content"] == "A lookup structure."


async def test_update_chat_session_can_clear_block_context(
    client: AsyncClient, ready_study: Study
):
    created = await client.post(
        f"/studies/{ready_study.id}/chat-sessions",
        json={"block_context": {"id": "block-1", "type": "quiz"}},
    )
    session_id = created.json()["id"]

    response = await client.patch(
        f"/studies/{ready_study.id}/chat-sessions/{session_id}",
        json={"block_context": None},
    )

    assert response.status_code == 200
    assert response.json()["block_context"] is None


async def test_update_chat_session_rejects_empty_title(
    client: AsyncClient, ready_study: Study
):
    created = await client.post(
        f"/studies/{ready_study.id}/chat-sessions",
        json={"title": "Tutor"},
    )

    response = await client.patch(
        f"/studies/{ready_study.id}/chat-sessions/{created.json()['id']}",
        json={"title": "   "},
    )

    assert response.status_code == 422


async def test_delete_chat_session(client: AsyncClient, ready_study: Study):
    created = await client.post(
        f"/studies/{ready_study.id}/chat-sessions",
        json={"title": "Tutor"},
    )
    session_id = created.json()["id"]

    response = await client.delete(
        f"/studies/{ready_study.id}/chat-sessions/{session_id}"
    )

    assert response.status_code == 204
    listing = await client.get(f"/studies/{ready_study.id}/chat-sessions")
    assert listing.json() == []


async def test_chat_session_not_found(client: AsyncClient, ready_study: Study):
    response = await client.patch(
        f"/studies/{ready_study.id}/chat-sessions/{uuid.uuid4()}",
        json={"title": "Missing"},
    )

    assert response.status_code == 404


async def test_chat_session_requires_existing_study(client: AsyncClient):
    response = await client.post(
        f"/studies/{uuid.uuid4()}/chat-sessions",
        json={"title": "Tutor"},
    )

    assert response.status_code == 404


async def test_delete_study_cascades_chat_sessions(
    client: AsyncClient,
    db_session: AsyncSession,
    ready_study: Study,
):
    created = await client.post(
        f"/studies/{ready_study.id}/chat-sessions",
        json={"title": "Tutor"},
    )

    response = await client.delete(f"/studies/{ready_study.id}")

    assert response.status_code == 204
    result = await db_session.execute(
        select(ChatSession).where(ChatSession.id == uuid.UUID(created.json()["id"]))
    )
    assert result.scalar_one_or_none() is None
