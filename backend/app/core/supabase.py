from __future__ import annotations

import uuid

import httpx

from app.core.config import settings


def get_storage_url(study_id: uuid.UUID, filename: str) -> str:
    bucket = settings.SUPABASE_STORAGE_BUCKET
    return (
        f"{settings.SUPABASE_URL}/storage/v1/object/public/{bucket}"
        f"/studies/{study_id}/{filename}"
    )


async def upload_file(
    content: bytes,
    filename: str,
    study_id: uuid.UUID,
) -> str:
    bucket = settings.SUPABASE_STORAGE_BUCKET
    url = (
        f"{settings.SUPABASE_URL}/storage/v1/object/{bucket}"
        f"/studies/{study_id}/{filename}"
    )

    headers = {
        "Authorization": f"Bearer {settings.SUPABASE_SECRET_KEY}",
        "apikey": settings.SUPABASE_SECRET_KEY,
        "Content-Type": "application/octet-stream",
    }

    async with httpx.AsyncClient() as client:
        response = await client.put(url, content=content, headers=headers)
        response.raise_for_status()

    return get_storage_url(study_id, filename)
