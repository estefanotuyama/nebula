import uuid
from io import BytesIO
from unittest import mock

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
async def test_list_studies_returns_items(client: AsyncClient, folder: Folder, ready_study: Study):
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
async def test_recent_studies_orders_by_updated_at(
    client: AsyncClient,
    db_session: AsyncSession,
    folder: Folder,
):
    from datetime import datetime, timedelta

    base = datetime.utcnow()
    older = Study(
        folder_id=folder.id,
        title="Older",
        status="ready",
        language="en",
        updated_at=base - timedelta(hours=2),
    )
    newer = Study(
        folder_id=folder.id,
        title="Newer",
        status="ready",
        language="en",
        updated_at=base,
    )
    db_session.add_all([older, newer])
    await db_session.flush()

    response = await client.get("/studies/recent", params={"limit": 5})
    assert response.status_code == 200
    titles = [item["title"] for item in response.json()]
    assert titles[0] == "Newer"
    assert "Older" in titles


@pytest.mark.asyncio
async def test_recent_studies_excludes_unready(
    client: AsyncClient,
    db_session: AsyncSession,
    folder: Folder,
    processing_study: Study,
    ready_study: Study,
):
    response = await client.get("/studies/recent", params={"limit": 5})
    assert response.status_code == 200
    ids = [item["id"] for item in response.json()]
    assert str(ready_study.id) in ids
    assert str(processing_study.id) not in ids


@pytest.mark.asyncio
async def test_recent_studies_respects_limit(
    client: AsyncClient,
    db_session: AsyncSession,
    folder: Folder,
):
    for i in range(3):
        db_session.add(
            Study(
                folder_id=folder.id,
                title=f"S{i}",
                status="ready",
                language="en",
            )
        )
    await db_session.flush()

    response = await client.get("/studies/recent", params={"limit": 2})
    assert response.status_code == 200
    assert len(response.json()) == 2


@pytest.mark.asyncio
async def test_recent_studies_invalid_limit(client: AsyncClient):
    response = await client.get("/studies/recent", params={"limit": 0})
    assert response.status_code == 400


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
async def test_get_study_processing_hides_blocks(client: AsyncClient, processing_study: Study):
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
async def test_get_folder_path_root_study(client: AsyncClient, db_session: AsyncSession):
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


@pytest.mark.asyncio
async def test_create_study_pptx_success(client: AsyncClient, db_session: AsyncSession, folder: Folder):
    with mock.patch("app.core.supabase.upload_file") as mock_upload:
        mock_upload.return_value = "https://example.com/file.pptx"

        # folder_id and language are query params (matches the frontend, which
        # sends only the file as multipart and the rest in the query string).
        response = await client.post(
            f"/studies?folder_id={folder.id}&language=en",
            files={
                "file": (
                    "lecture.pptx",
                    BytesIO(b"fake pptx content"),
                    "application/vnd.openxmlformats-officedocument.presentationml.presentation",
                )
            },
        )

    assert response.status_code == 201
    data = response.json()
    assert "study_id" in data
    assert data["status"] == "processing"
    study = await db_session.get(Study, uuid.UUID(data["study_id"]))
    assert study is not None
    assert study.folder_id == folder.id


@pytest.mark.asyncio
async def test_create_study_pdf_success(client: AsyncClient, folder: Folder):
    with mock.patch("app.core.supabase.upload_file") as mock_upload:
        mock_upload.return_value = "https://example.com/file.pdf"

        response = await client.post(
            f"/studies?folder_id={folder.id}&language=en",
            files={"file": ("lecture.pdf", BytesIO(b"fake pdf content"), "application/pdf")},
        )

    assert response.status_code == 201
    data = response.json()
    assert "study_id" in data
    assert data["status"] == "processing"


@pytest.mark.asyncio
async def test_create_study_unknown_folder_returns_404(client: AsyncClient):
    """A non-existent folder_id must 404 (validated before any upload), not
    escape as a raw 500 from a DB IntegrityError. folder_id is a query param,
    so it must be sent in the query string (not form data)."""
    response = await client.post(
        f"/studies?folder_id={uuid.uuid4()}&language=en",
        files={"file": ("lecture.pdf", BytesIO(b"fake pdf content"), "application/pdf")},
    )
    assert response.status_code == 404


@pytest.mark.asyncio
async def test_update_study_blank_language_rejected(client: AsyncClient, ready_study: Study):
    response = await client.patch(f"/studies/{ready_study.id}", json={"language": "  "})
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_create_study_unsupported_file_type(client: AsyncClient, folder: Folder):
    response = await client.post(
        "/studies",
        data={
            "folder_id": str(folder.id),
            "language": "en",
        },
        files={"file": ("lecture.txt", BytesIO(b"text content"), "text/plain")},
    )

    assert response.status_code == 422
    assert "Unsupported file type" in response.json()["detail"]


@pytest.mark.asyncio
async def test_create_study_file_too_large(client: AsyncClient, folder: Folder):
    large_content = b"x" * (51 * 1024 * 1024)
    response = await client.post(
        "/studies",
        data={
            "folder_id": str(folder.id),
            "language": "en",
        },
        files={
            "file": (
                "large.pptx",
                BytesIO(large_content),
                "application/vnd.openxmlformats-officedocument.presentationml.presentation",
            )
        },
    )

    assert response.status_code == 413
    assert "File too large" in response.json()["detail"]


@pytest.mark.asyncio
async def test_create_study_no_file(client: AsyncClient, folder: Folder):
    response = await client.post(
        "/studies",
        data={
            "folder_id": str(folder.id),
            "language": "en",
        },
    )

    assert response.status_code == 400


@pytest.mark.asyncio
async def test_update_study_title(client: AsyncClient, ready_study: Study):
    response = await client.patch(f"/studies/{ready_study.id}", json={"title": "Updated Title"})
    assert response.status_code == 200
    assert response.json()["title"] == "Updated Title"


@pytest.mark.asyncio
async def test_update_study_language(client: AsyncClient, ready_study: Study):
    response = await client.patch(f"/studies/{ready_study.id}", json={"language": "pt"})
    assert response.status_code == 200
    assert response.json()["language"] == "pt"


@pytest.mark.asyncio
async def test_update_study_folder(client: AsyncClient, ready_study: Study, db_session: AsyncSession):
    other_folder = Folder(name="Other Folder")
    db_session.add(other_folder)
    await db_session.commit()  # commit so the service's session can see it

    response = await client.patch(f"/studies/{ready_study.id}", json={"folder_id": str(other_folder.id)})
    assert response.status_code == 200

    # Should now appear in the new folder
    listing = await client.get("/studies", params={"folder_id": str(other_folder.id)})
    assert any(s["id"] == str(ready_study.id) for s in listing.json())


@pytest.mark.asyncio
async def test_update_study_not_found(client: AsyncClient):
    fake_id = str(uuid.uuid4())
    response = await client.patch(f"/studies/{fake_id}", json={"title": "X"})
    assert response.status_code == 404


@pytest.mark.asyncio
async def test_delete_study(client: AsyncClient, ready_study: Study, folder: Folder):
    with (
        mock.patch("app.core.supabase.delete_file", new=mock.AsyncMock()) as mock_delete,
        mock.patch("app.core.supabase.delete_study_images", new=mock.AsyncMock()) as mock_images,
    ):
        response = await client.delete(f"/studies/{ready_study.id}")

    assert response.status_code == 204
    mock_delete.assert_awaited_once()
    # Extracted images are cleaned up too, not just the source file.
    mock_images.assert_awaited_once()

    get_response = await client.get(f"/studies/{ready_study.id}")
    assert get_response.status_code == 404


@pytest.mark.asyncio
async def test_delete_study_not_found(client: AsyncClient):
    fake_id = str(uuid.uuid4())
    response = await client.delete(f"/studies/{fake_id}")
    assert response.status_code == 404


@pytest.mark.asyncio
async def test_delete_study_storage_failure_still_deletes_record(client: AsyncClient, ready_study: Study):
    """Supabase errors should not prevent DB deletion."""
    with (
        mock.patch("app.core.supabase.delete_file", side_effect=Exception("network error")),
        mock.patch("app.core.supabase.delete_study_images", side_effect=Exception("network error")),
    ):
        response = await client.delete(f"/studies/{ready_study.id}")

    assert response.status_code == 204

    get_response = await client.get(f"/studies/{ready_study.id}")
    assert get_response.status_code == 404


@pytest.fixture
async def failed_study(db_session: AsyncSession, folder: Folder) -> Study:
    study = Study(
        folder_id=folder.id,
        title="Lecture failed",
        status="failed",
        language="en",
        source_filename="lec.pptx",
        source_file_url="/files/lec.pptx",
    )
    db_session.add(study)
    await db_session.flush()
    return study


@pytest.mark.asyncio
async def test_retry_study_resets_failed_to_processing(
    client: AsyncClient,
    db_session: AsyncSession,
    failed_study: Study,
):
    response = await client.post(f"/studies/{failed_study.id}/retry")

    assert response.status_code == 200
    body = response.json()
    assert body["study_id"] == str(failed_study.id)
    assert body["status"] == "processing"

    await db_session.refresh(failed_study)
    assert failed_study.status == "processing"
    assert failed_study.generated_at is None


@pytest.mark.asyncio
async def test_retry_study_returns_409_for_ready_study(
    client: AsyncClient,
    ready_study: Study,
):
    response = await client.post(f"/studies/{ready_study.id}/retry")

    assert response.status_code == 409
    assert "ready" in response.json()["detail"]


@pytest.mark.asyncio
async def test_retry_study_returns_409_for_processing_study(
    client: AsyncClient,
    processing_study: Study,
):
    response = await client.post(f"/studies/{processing_study.id}/retry")

    assert response.status_code == 409


@pytest.mark.asyncio
async def test_retry_study_returns_404_for_missing_study(client: AsyncClient):
    response = await client.post(f"/studies/{uuid.uuid4()}/retry")

    assert response.status_code == 404


@pytest.mark.asyncio
async def test_fail_stale_processing_studies(
    db_session: AsyncSession,
    processing_study: Study,
    ready_study: Study,
):
    """Startup sweep flips orphaned 'processing' studies to 'failed' and leaves
    others untouched."""
    from app.studies.service import fail_stale_processing_studies

    count = await fail_stale_processing_studies(db_session)

    await db_session.refresh(processing_study)
    await db_session.refresh(ready_study)
    assert processing_study.status == "failed"
    assert ready_study.status == "ready"
    assert count >= 1
