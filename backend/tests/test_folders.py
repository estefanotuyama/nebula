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
    assert data["study_count"] == 0
    assert data["subfolder_count"] == 0
    assert "id" in data
    assert "created_at" in data
    assert "updated_at" in data


@pytest.mark.asyncio
async def test_create_subfolder(client: AsyncClient):
    parent = await client.post("/folders", json={"name": "Root"})
    parent_id = parent.json()["id"]

    response = await client.post("/folders", json={"name": "26.1", "parent_id": parent_id})
    assert response.status_code == 201
    assert response.json()["parent_id"] == parent_id


@pytest.mark.asyncio
async def test_create_folder_invalid_parent(client: AsyncClient):
    fake_id = str(uuid.uuid4())
    response = await client.post("/folders", json={"name": "Orphan", "parent_id": fake_id})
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
async def test_counts_for_leaf_folder_with_direct_studies(client: AsyncClient, db_session: AsyncSession):
    folder = await client.post("/folders", json={"name": "Leaf"})
    folder_id = folder.json()["id"]

    for _ in range(2):
        db_session.add(
            Study(
                folder_id=uuid.UUID(folder_id),
                source_filename="test.pdf",
                source_file_url="https://example.com/test.pdf",
            )
        )
    await db_session.flush()

    data = (await client.get("/folders")).json()
    assert len(data) == 1
    assert data[0]["study_count"] == 2
    assert data[0]["subfolder_count"] == 0


@pytest.mark.asyncio
async def test_study_count_recurses_into_subfolders(client: AsyncClient, db_session: AsyncSession):
    """A folder whose studies live in nested subfolders should still report
    the full recursive count, not zero. This was the bug behind
    'AI Engineering' showing 01 STUDY when it had several nested ones."""
    root = await client.post("/folders", json={"name": "Root"})
    root_id = root.json()["id"]

    mid = await client.post("/folders", json={"name": "Mid", "parent_id": root_id})
    mid_id = mid.json()["id"]

    leaf = await client.post("/folders", json={"name": "Leaf", "parent_id": mid_id})
    leaf_id = leaf.json()["id"]

    # 3 studies, all nested two levels deep under root
    for _ in range(3):
        db_session.add(
            Study(
                folder_id=uuid.UUID(leaf_id),
                source_filename="test.pdf",
                source_file_url="https://example.com/test.pdf",
            )
        )
    await db_session.flush()

    root_data = (await client.get("/folders")).json()
    assert len(root_data) == 1
    # Root: 0 direct studies, but 3 reachable via descendants. 1 direct subfolder.
    assert root_data[0]["study_count"] == 3
    assert root_data[0]["subfolder_count"] == 1

    mid_data = (await client.get(f"/folders?parent_id={root_id}")).json()
    assert len(mid_data) == 1
    assert mid_data[0]["study_count"] == 3
    assert mid_data[0]["subfolder_count"] == 1


@pytest.mark.asyncio
async def test_study_count_excludes_failed_studies(client: AsyncClient, db_session: AsyncSession):
    folder = await client.post("/folders", json={"name": "Mixed"})
    folder_id = folder.json()["id"]

    db_session.add(
        Study(
            folder_id=uuid.UUID(folder_id),
            source_filename="ok.pdf",
            source_file_url="https://example.com/ok.pdf",
        )
    )
    db_session.add(
        Study(
            folder_id=uuid.UUID(folder_id),
            source_filename="bad.pdf",
            source_file_url="https://example.com/bad.pdf",
            status="failed",
        )
    )
    await db_session.flush()

    data = (await client.get("/folders")).json()
    assert data[0]["study_count"] == 1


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
    response = await client.post("/folders", json={"name": "Child", "parent_id": parent_id})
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
