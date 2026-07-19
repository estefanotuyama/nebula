from pathlib import Path
from uuid import UUID

from app.sources.parser import ImageRef

_MIME_TO_EXT = {
    "image/png": "png",
    "image/jpeg": "jpg",
    "image/webp": "webp",
    "image/heic": "heic",
    "image/heif": "heif",
}


class AssetStorage:
    """Local-disk source storage (§4.7 — Supabase dropped; a local-first MVP owns no cloud bucket)."""

    def __init__(self, base_dir: str) -> None:
        self._base = Path(base_dir)

    def store_original(self, source_id: UUID, content: bytes, extension: str) -> str:
        key = f"sources/{source_id}/original.{extension}"
        self._write(key, content)
        return key

    def read_original(self, storage_key: str) -> bytes:
        return (self._base / storage_key).read_bytes()

    def store_asset(self, source_id: UUID, image: ImageRef) -> str:
        extension = _MIME_TO_EXT.get(image.mime_type, "bin")
        key = f"sources/{source_id}/assets/p{image.slide_number}-{image.image_index}.{extension}"
        self._write(key, image.data)
        return key

    def _write(self, key: str, content: bytes) -> None:
        path = self._base / key
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
