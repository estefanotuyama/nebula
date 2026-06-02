from __future__ import annotations

import asyncio
import logging
import uuid
from urllib.parse import quote

import httpx

from app.core.config import settings

logger = logging.getLogger(__name__)

# Bounded retry for transient storage failures (connection blips, 429, 5xx).
_MAX_RETRIES = 2
_BASE_DELAY = 0.5


def get_storage_url(study_id: uuid.UUID, filename: str) -> str:
    bucket = settings.SUPABASE_STORAGE_BUCKET
    encoded = quote(filename, safe="")
    return f"{settings.SUPABASE_URL}/storage/v1/object/public/{bucket}/studies/{study_id}/{encoded}"


def _auth_headers() -> dict[str, str]:
    return {
        "Authorization": f"Bearer {settings.SUPABASE_SECRET_KEY}",
        "apikey": settings.SUPABASE_SECRET_KEY,
    }


async def _send_with_retry(
    client: httpx.AsyncClient,
    method: str,
    url: str,
    **kwargs,
) -> httpx.Response:
    """Send a request, retrying transient transport errors and 429/5xx with
    exponential backoff. The caller still owns ``raise_for_status``."""
    for attempt in range(_MAX_RETRIES + 1):
        if attempt:
            await asyncio.sleep(_BASE_DELAY * (2 ** (attempt - 1)))
        try:
            response = await client.request(method, url, **kwargs)
        except httpx.TransportError:
            if attempt == _MAX_RETRIES:
                raise
            logger.warning("Storage %s %s transport error, retrying", method, url, exc_info=True)
            continue
        if (response.status_code == 429 or response.status_code >= 500) and attempt < _MAX_RETRIES:
            logger.warning("Storage %s %s returned %d, retrying", method, url, response.status_code)
            continue
        return response
    raise RuntimeError("unreachable")  # loop always returns or raises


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
    url = f"{settings.SUPABASE_URL}/storage/v1/object/{bucket}/studies/{study_id}/{encoded}"

    headers = {**_auth_headers(), "Content-Type": "application/octet-stream"}

    async with httpx.AsyncClient(timeout=120) as client:
        response = await _send_with_retry(client, "PUT", url, content=content, headers=headers)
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
    url = f"{settings.SUPABASE_URL}/storage/v1/object/{bucket}/studies/{study_id}/{encoded}"

    async with httpx.AsyncClient(timeout=30) as client:
        response = await _send_with_retry(client, "DELETE", url, headers=_auth_headers())
        response.raise_for_status()


async def delete_study_images(study_id: uuid.UUID) -> None:
    """Delete all extracted images for a study (``studies/{id}/images/*``).

    Lists the images folder then bulk-deletes it. Without this, every image a
    deck yields is orphaned in storage when its study is deleted.

    :raises httpx.HTTPStatusError: If a list/delete call fails.
    """
    bucket = settings.SUPABASE_STORAGE_BUCKET
    prefix = f"studies/{study_id}/images"
    headers = {**_auth_headers(), "Content-Type": "application/json"}

    async with httpx.AsyncClient(timeout=30) as client:
        list_url = f"{settings.SUPABASE_URL}/storage/v1/object/list/{bucket}"
        listing = await _send_with_retry(
            client, "POST", list_url, headers=headers, json={"prefix": prefix, "limit": 1000}
        )
        listing.raise_for_status()
        paths = [f"{prefix}/{obj['name']}" for obj in listing.json() if obj.get("name")]
        if not paths:
            return

        delete_url = f"{settings.SUPABASE_URL}/storage/v1/object/{bucket}"
        removal = await _send_with_retry(
            client, "DELETE", delete_url, headers=headers, json={"prefixes": paths}
        )
        removal.raise_for_status()
