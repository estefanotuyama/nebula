from __future__ import annotations

import uuid
from urllib.parse import quote

import httpx

from app.core.config import settings


def get_storage_url(study_id: uuid.UUID, filename: str) -> str:
    bucket = settings.SUPABASE_STORAGE_BUCKET
    encoded = quote(filename, safe="")
    return (
        f"{settings.SUPABASE_URL}/storage/v1/object/public/{bucket}"
        f"/studies/{study_id}/{encoded}"
    )


def _auth_headers() -> dict[str, str]:
    return {
        "Authorization": f"Bearer {settings.SUPABASE_SECRET_KEY}",
        "apikey": settings.SUPABASE_SECRET_KEY,
    }


async def upload_file(
    content: bytes,
    filename: str,
    study_id: uuid.UUID,
) -> str:
    """Upload file to Supabase Storage and return public URL.

    :param content: Raw file bytes.
    :param filename: Original filename (e.g., "lecture slides.pdf").
    :param study_id: UUID of the study this file belongs to.
    :returns: Public URL to access the uploaded file.
    :raises httpx.HTTPStatusError: If upload fails.
    """
    bucket = settings.SUPABASE_STORAGE_BUCKET
    encoded = quote(filename, safe="")
    url = (
        f"{settings.SUPABASE_URL}/storage/v1/object/{bucket}"
        f"/studies/{study_id}/{encoded}"
    )

    headers = {**_auth_headers(), "Content-Type": "application/octet-stream"}

    async with httpx.AsyncClient(timeout=120) as client:
        response = await client.put(url, content=content, headers=headers)
        response.raise_for_status()

    return get_storage_url(study_id, filename)


async def delete_file(study_id: uuid.UUID, filename: str) -> None:
    """Delete a file from Supabase Storage.

    :param study_id: UUID of the study the file belongs to.
    :param filename: Original filename (un-encoded; will be encoded internally).
    :raises httpx.HTTPStatusError: If deletion fails.
    """
    bucket = settings.SUPABASE_STORAGE_BUCKET
    encoded = quote(filename, safe="")
    url = (
        f"{settings.SUPABASE_URL}/storage/v1/object/{bucket}"
        f"/studies/{study_id}/{encoded}"
    )

    async with httpx.AsyncClient(timeout=30) as client:
        response = await client.delete(url, headers=_auth_headers())
        response.raise_for_status()
