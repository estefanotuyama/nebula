import uuid

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.folders.models import Folder
from app.studies.models import Study


@pytest.fixture
async def folder(db_session: AsyncSession) -> Folder:
    folder = Folder(name="Test Folder")
    db_session.add(folder)
    await db_session.flush()
    return folder


@pytest.fixture
async def ready_study(db_session: AsyncSession, folder: Folder) -> Study:
    study = Study(
        folder_id=folder.id,
        title="Lecture 1",
        summary="Intro to testing",
        status="ready",
        language="en",
        source_filename="lecture1.pptx",
        source_file_url="/files/lecture1.pptx",
        total_slides=10,
        blocks=[{"type": "text", "content": "Hello"}],
    )
    db_session.add(study)
    await db_session.flush()
    return study


@pytest.fixture
async def processing_study(db_session: AsyncSession, folder: Folder) -> Study:
    study = Study(
        folder_id=folder.id,
        title="Lecture 2",
        status="processing",
        language="en",
        source_filename="lecture2.pptx",
        source_file_url="/files/lecture2.pptx",
    )
    db_session.add(study)
    await db_session.flush()
    return study


@pytest.mark.asyncio
async def test_list_studies_empty_folder(client: AsyncClient, folder: Folder):
    response = await client.get("/studies", params={"folder_id": str(folder.id)})
    assert response.status_code == 200
    assert response.json() == []


@pytest.mark.asyncio
async def test_list_studies_returns_items(
    client: AsyncClient, folder: Folder, ready_study: Study
):
    response = await client.get("/studies", params={"folder_id": str(folder.id)})
    assert response.status_code == 200
    data = response.json()
    assert len(data) == 1
    item = data[0]
    assert item["id"] == str(ready_study.id)
    assert item["title"] == "Lecture 1"
    assert item["status"] == "ready"
    assert item["source_filename"] == "lecture1.pptx"
    assert item["total_slides"] == 10
    assert "blocks" not in item
    assert "source_file_url" not in item


@pytest.mark.asyncio
async def test_list_studies_folder_not_found(client: AsyncClient):
    fake_id = str(uuid.uuid4())
    response = await client.get("/studies", params={"folder_id": fake_id})
    assert response.status_code == 404


@pytest.mark.asyncio
async def test_list_studies_requires_folder_id(client: AsyncClient):
    response = await client.get("/studies")
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_get_study(client: AsyncClient, ready_study: Study):
    response = await client.get(f"/studies/{ready_study.id}")
    assert response.status_code == 200
    data = response.json()
    assert data["id"] == str(ready_study.id)
    assert data["title"] == "Lecture 1"
    assert data["blocks"] == [{"type": "text", "content": "Hello"}]
    assert data["source_file_url"] == "/files/lecture1.pptx"
    assert "generated_at" in data
    assert "updated_at" in data


@pytest.mark.asyncio
async def test_get_study_processing_hides_blocks(
    client: AsyncClient, processing_study: Study
):
    response = await client.get(f"/studies/{processing_study.id}")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "processing"
    assert data["blocks"] is None


@pytest.mark.asyncio
async def test_get_study_not_found(client: AsyncClient):
    fake_id = str(uuid.uuid4())
    response = await client.get(f"/studies/{fake_id}")
    assert response.status_code == 404


@pytest.mark.asyncio
async def test_get_folder_path(client: AsyncClient, ready_study: Study):
    response = await client.get(f"/studies/{ready_study.id}/path")
    assert response.status_code == 200
    data = response.json()
    assert len(data) == 1
    assert data[0]["name"] == "Test Folder"


@pytest.mark.asyncio
async def test_get_folder_path_root_study(
    client: AsyncClient, db_session: AsyncSession
):
    study = Study(
        title="Root Study",
        status="ready",
        language="en",
        source_filename="test.pdf",
        source_file_url="/files/test.pdf",
    )
    db_session.add(study)
    await db_session.flush()

    response = await client.get(f"/studies/{study.id}/path")
    assert response.status_code == 200
    assert response.json() == []


@pytest.mark.asyncio
async def test_get_folder_path_not_found(client: AsyncClient):
    fake_id = str(uuid.uuid4())
    response = await client.get(f"/studies/{fake_id}/path")
    assert response.status_code == 404
