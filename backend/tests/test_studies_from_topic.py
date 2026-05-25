import json
import uuid

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.folders.models import Folder
from app.studies.models import Study


@pytest.fixture
async def folder(db_session: AsyncSession) -> Folder:
    folder = Folder(name="Networks")
    db_session.add(folder)
    await db_session.flush()
    return folder


@pytest.mark.asyncio
async def test_create_study_from_topic_sets_topic_source_fields(
    client: AsyncClient,
    db_session: AsyncSession,
    folder: Folder,
):
    transcript = [
        {"role": "user", "content": "I want to learn TCP/IP."},
        {"role": "assistant", "content": "Any specific layer?"},
        {"role": "user", "content": "Focus on packets and routing."},
    ]

    response = await client.post(
        "/studies/from-topic",
        json={
            "transcript": transcript,
            "language": "en",
            "folder_id": str(folder.id),
        },
    )

    assert response.status_code == 201
    data = response.json()
    assert data["status"] == "processing"

    study = await db_session.get(Study, uuid.UUID(data["study_id"]))
    assert study is not None
    assert study.folder_id == folder.id
    assert study.source_type == "topic"
    assert study.source_filename is None
    assert study.source_file_url is None
    assert json.loads(study.source_text) == transcript
    assert study.total_slides is None


@pytest.mark.asyncio
async def test_create_study_from_topic_rejects_empty_transcript(
    client: AsyncClient,
):
    response = await client.post(
        "/studies/from-topic",
        json={"transcript": [], "language": "en"},
    )

    assert response.status_code == 400
    assert "Transcript is required" in response.json()["detail"]


@pytest.mark.asyncio
async def test_create_study_from_topic_rejects_transcript_without_user_message(
    client: AsyncClient,
):
    response = await client.post(
        "/studies/from-topic",
        json={
            "transcript": [{"role": "assistant", "content": "What would you like to learn?"}],
            "language": "en",
        },
    )

    assert response.status_code == 400
    assert "at least one user message" in response.json()["detail"]


@pytest.mark.asyncio
async def test_create_study_from_topic_persists_outline(
    client: AsyncClient,
    db_session: AsyncSession,
):
    transcript = [{"role": "user", "content": "Teach me database normalization."}]
    outline = {
        "title": "Database Normalization",
        "scope_summary": "Covers 1NF, 2NF, 3NF with examples.",
        "core_insight": "Every fact lives in exactly one place.",
        "prerequisites": ["SQL basics"],
        "preamble_blocks": [
            {"type": "text", "brief": "Lead: introduce normalization and why it matters."},
        ],
        "sections": [
            {
                "heading": "Why normalize",
                "color": "violet",
                "learning_goal": "Explain update anomalies.",
                "concepts": ["redundancy", "anomalies"],
                "blocks": [
                    {"type": "text", "brief": "Explain redundancy with a concrete example."},
                    {"type": "comparison", "brief": "Contrast denormalized vs normalized update behavior."},
                    {"type": "key_points", "brief": "Summarize the three anomalies redundancy causes."},
                ],
                "pedagogy_notes": "Open with motivation, not formalism.",
            }
        ],
        "estimated_block_count": 18,
    }

    response = await client.post(
        "/studies/from-topic",
        json={
            "transcript": transcript,
            "language": "en",
            "outline": outline,
        },
    )

    assert response.status_code == 201
    study = await db_session.get(Study, uuid.UUID(response.json()["study_id"]))
    assert study is not None
    assert study.source_outline is not None
    assert study.source_outline["title"] == "Database Normalization"
    assert study.source_outline["sections"][0]["color"] == "violet"


@pytest.mark.asyncio
async def test_create_study_from_topic_rejects_oversized_client_outline(
    client: AsyncClient,
):
    """A client-submitted outline with too many sections must be rejected at the
    request boundary, not silently rendered."""
    section_template = {
        "heading": "Section",
        "color": "violet",
        "learning_goal": "Learn the thing.",
        "concepts": ["a", "b"],
        "blocks": [{"type": "text", "brief": "Cover the load-bearing concept."}],
        "pedagogy_notes": "Notes.",
    }
    outline = {
        "title": "Oversized",
        "scope_summary": "x",
        "core_insight": "y",
        "prerequisites": [],
        "preamble_blocks": [{"type": "text", "brief": "Lead text."}],
        "sections": [section_template] * 9,
        "estimated_block_count": 30,
    }

    response = await client.post(
        "/studies/from-topic",
        json={
            "transcript": [{"role": "user", "content": "go"}],
            "language": "en",
            "outline": outline,
        },
    )

    assert response.status_code == 422


@pytest.mark.asyncio
async def test_create_study_from_topic_returns_404_for_missing_folder(
    client: AsyncClient,
):
    response = await client.post(
        "/studies/from-topic",
        json={
            "transcript": [{"role": "user", "content": "Learn DNS"}],
            "language": "en",
            "folder_id": str(uuid.uuid4()),
        },
    )

    assert response.status_code == 404
