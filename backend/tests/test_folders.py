import uuid

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.folders.models import Folder
from app.studies.models import Study


@pytest.mark.asyncio
async def test_list_folders_empty(client: AsyncClient):
    response = await client.get("/folders")
    assert response.status_code == 200
    assert response.json() == []


@pytest.mark.asyncio
async def test_create_folder_at_root(client: AsyncClient):
    response = await client.post("/folders", json={"name": "2026"})
    assert response.status_code == 201
    data = response.json()
    assert data["name"] == "2026"
    assert data["parent_id"] is None
    assert data["item_count"] == 0
    assert "id" in data
    assert "created_at" in data
    assert "updated_at" in data


@pytest.mark.asyncio
async def test_create_subfolder(client: AsyncClient):
    parent = await client.post("/folders", json={"name": "Root"})
    parent_id = parent.json()["id"]

    response = await client.post(
        "/folders", json={"name": "26.1", "parent_id": parent_id}
    )
    assert response.status_code == 201
    assert response.json()["parent_id"] == parent_id


@pytest.mark.asyncio
async def test_create_folder_invalid_parent(client: AsyncClient):
    fake_id = str(uuid.uuid4())
    response = await client.post(
        "/folders", json={"name": "Orphan", "parent_id": fake_id}
    )
    assert response.status_code == 400


@pytest.mark.asyncio
async def test_create_folder_empty_name(client: AsyncClient):
    response = await client.post("/folders", json={"name": ""})
    assert response.status_code == 422

    response = await client.post("/folders", json={"name": "   "})
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_list_root_folders(client: AsyncClient):
    await client.post("/folders", json={"name": "A"})
    await client.post("/folders", json={"name": "B"})

    response = await client.get("/folders")
    assert response.status_code == 200
    names = {f["name"] for f in response.json()}
    assert names == {"A", "B"}


@pytest.mark.asyncio
async def test_list_child_folders(client: AsyncClient):
    parent = await client.post("/folders", json={"name": "Parent"})
    parent_id = parent.json()["id"]

    await client.post("/folders", json={"name": "Child1", "parent_id": parent_id})
    await client.post("/folders", json={"name": "Child2", "parent_id": parent_id})

    response = await client.get(f"/folders?parent_id={parent_id}")
    assert response.status_code == 200
    children = response.json()
    assert len(children) == 2
    assert {c["name"] for c in children} == {"Child1", "Child2"}

    root = await client.get("/folders")
    assert len(root.json()) == 1


@pytest.mark.asyncio
async def test_item_count(client: AsyncClient, db_session: AsyncSession):
    parent = await client.post("/folders", json={"name": "Semester"})
    parent_id = parent.json()["id"]

    await client.post("/folders", json={"name": "Sub1", "parent_id": parent_id})
    await client.post("/folders", json={"name": "Sub2", "parent_id": parent_id})

    study = Study(
        folder_id=uuid.UUID(parent_id),
        source_filename="test.pdf",
        source_file_url="https://example.com/test.pdf",
    )
    db_session.add(study)
    await db_session.flush()

    response = await client.get("/folders")
    data = response.json()
    assert len(data) == 1
    assert data[0]["item_count"] == 3


@pytest.mark.asyncio
async def test_rename_folder(client: AsyncClient):
    folder = await client.post("/folders", json={"name": "Old"})
    folder_id = folder.json()["id"]

    response = await client.patch(f"/folders/{folder_id}", json={"name": "New"})
    assert response.status_code == 200
    assert response.json()["name"] == "New"


@pytest.mark.asyncio
async def test_rename_folder_not_found(client: AsyncClient):
    fake_id = str(uuid.uuid4())
    response = await client.patch(f"/folders/{fake_id}", json={"name": "X"})
    assert response.status_code == 404


@pytest.mark.asyncio
async def test_rename_folder_empty_name(client: AsyncClient):
    folder = await client.post("/folders", json={"name": "Valid"})
    folder_id = folder.json()["id"]

    response = await client.patch(f"/folders/{folder_id}", json={"name": ""})
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_delete_folder(client: AsyncClient):
    folder = await client.post("/folders", json={"name": "ToDelete"})
    folder_id = folder.json()["id"]

    response = await client.delete(f"/folders/{folder_id}")
    assert response.status_code == 204

    listing = await client.get("/folders")
    assert listing.json() == []


@pytest.mark.asyncio
async def test_delete_folder_not_found(client: AsyncClient):
    fake_id = str(uuid.uuid4())
    response = await client.delete(f"/folders/{fake_id}")
    assert response.status_code == 404


@pytest.mark.asyncio
async def test_create_folder_duplicate_name_at_root(client: AsyncClient):
    await client.post("/folders", json={"name": "Important"})
    response = await client.post("/folders", json={"name": "Important"})
    assert response.status_code == 400
    assert "already exists" in response.json()["detail"]


@pytest.mark.asyncio
async def test_create_folder_duplicate_name_in_subfolder(client: AsyncClient):
    parent = await client.post("/folders", json={"name": "Parent"})
    parent_id = parent.json()["id"]

    await client.post("/folders", json={"name": "Child", "parent_id": parent_id})
    response = await client.post(
        "/folders", json={"name": "Child", "parent_id": parent_id}
    )
    assert response.status_code == 400
    assert "already exists" in response.json()["detail"]


@pytest.mark.asyncio
async def test_rename_folder_to_existing_sibling_name(client: AsyncClient):
    parent = await client.post("/folders", json={"name": "Parent"})
    parent_id = parent.json()["id"]

    await client.post("/folders", json={"name": "A", "parent_id": parent_id})
    b = await client.post("/folders", json={"name": "B", "parent_id": parent_id})
    b_id = b.json()["id"]

    response = await client.patch(f"/folders/{b_id}", json={"name": "A"})
    assert response.status_code == 400
    assert "already exists" in response.json()["detail"]


@pytest.mark.asyncio
async def test_rename_folder_same_name_allowed(client: AsyncClient):
    """Renaming a folder to its own current name should succeed (idempotent)."""
    folder = await client.post("/folders", json={"name": "Stable"})
    folder_id = folder.json()["id"]

    response = await client.patch(f"/folders/{folder_id}", json={"name": "Stable"})
    assert response.status_code == 200
    assert response.json()["name"] == "Stable"


@pytest.mark.asyncio
async def test_delete_folder_cascades(client: AsyncClient, db_session: AsyncSession):
    parent = await client.post("/folders", json={"name": "Parent"})
    parent_id = parent.json()["id"]

    await client.post("/folders", json={"name": "Child", "parent_id": parent_id})

    study = Study(
        folder_id=uuid.UUID(parent_id),
        source_filename="lecture.pdf",
        source_file_url="https://example.com/lecture.pdf",
    )
    db_session.add(study)
    await db_session.commit()

    response = await client.delete(f"/folders/{parent_id}")
    assert response.status_code == 204

    db_session.expire_all()

    folders = await db_session.execute(select(Folder))
    assert len(folders.all()) == 0

    studies = await db_session.execute(select(Study))
    assert len(studies.all()) == 0
