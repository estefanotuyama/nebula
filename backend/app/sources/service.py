import hashlib
from datetime import UTC, datetime
from uuid import UUID, uuid4

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.exceptions import BadRequestError, ConflictError, NotFoundError
from app.sources.grounding import GroundingPack, build_grounding_pack
from app.sources.models import Source, SourcePage
from app.sources.parser import ParseError, sniff_mime
from app.sources.schemas import (
    SourceAttachReceipt,
    SourcePageView,
    SourceReadError,
    SourceReadResult,
)
from app.sources.storage import AssetStorage
from app.studies.models import Study

READ_PAGES_LIMIT = 8


def estimate_tokens(text: str) -> int:
    return (len(text) + 3) // 4


async def set_source_deleted(
    *,
    session: AsyncSession,
    user_id: UUID,
    source_id: UUID,
    deleted: bool,
) -> None:
    # §4.6 soft delete: the original upload row is hidden, never purged (hard purge is [LATER]).
    source = await session.scalar(
        select(Source).where(Source.id == source_id, Source.user_id == user_id).with_for_update()
    )
    if source is None:
        raise NotFoundError("Source", str(source_id))
    source.deleted_at = datetime.now(UTC) if deleted else None


def prepare_source(
    storage: AssetStorage,
    *,
    user_id: UUID,
    study_id: UUID,
    filename: str,
    content: bytes,
    max_bytes: int,
) -> Source:
    """Validate an upload, persist the original to disk, and build an unsaved uploaded Source row."""
    if len(content) > max_bytes:
        raise BadRequestError("the source exceeds the upload size limit", detail={"reason": "too_large"})
    try:
        kind, mime = sniff_mime(content)
    except ParseError as exc:
        raise BadRequestError(exc.message, detail={"reason": exc.code}) from exc
    now = datetime.now(UTC)
    source_id = uuid4()
    storage_key = storage.store_original(source_id, content, kind)
    return Source(
        id=source_id,
        user_id=user_id,
        study_id=study_id,
        topic_id=None,
        filename=filename,
        storage_key=storage_key,
        mime=mime,
        bytes=len(content),
        content_hash=hashlib.sha256(content).hexdigest(),
        status="uploaded",
        created_at=now,
        updated_at=now,
    )


async def reject_existing_study_source(session: AsyncSession, study_id: UUID) -> None:
    existing = await session.scalar(
        select(Source.id).where(Source.study_id == study_id, Source.deleted_at.is_(None))
    )
    if existing is not None:
        raise ConflictError("a study may hold only one source in the MVP")


def source_status_payload(source: Source) -> dict[str, object]:
    return {
        "source_id": str(source.id),
        "filename": source.filename,
        "status": source.status,
        "error_code": source.error_code,
        "page_count": source.page_count,
    }


class SourceService:
    def __init__(
        self,
        *,
        session_factory: async_sessionmaker[AsyncSession],
        storage: AssetStorage,
        grounding_token_budget: int,
    ) -> None:
        self._session_factory = session_factory
        self._storage = storage
        self._grounding_token_budget = grounding_token_budget

    async def grounding_pack(
        self,
        *,
        study_id: UUID,
        source_ids: tuple[UUID, ...] | None = None,
        required_pages: frozenset[tuple[UUID, int]] = frozenset(),
        required_only: bool = False,
    ) -> GroundingPack:
        async with self._session_factory() as session:
            study = await session.get(Study, study_id)
            if study is None:
                return GroundingPack(pages=(), omitted_pages=0)
            return await build_grounding_pack(
                session,
                study,
                token_budget=self._grounding_token_budget,
                source_ids=source_ids,
                required_pages=required_pages,
                required_only=required_only,
            )

    async def read_pages(
        self,
        *,
        study_id: UUID,
        user_id: UUID,
        source_id: UUID,
        pages: tuple[int, ...],
    ) -> SourceReadResult | SourceReadError:
        async with self._session_factory() as session:
            study = await session.get(Study, study_id)
            if study is None:
                return SourceReadError(code="not_found", message="Study not found")
            source = await self._owned_ready_source(session, study, user_id=user_id, source_id=source_id)
            if source is None:
                return SourceReadError(
                    code="source_not_available",
                    message="the source is not attached to this study or is not ready",
                )
            requested = tuple(dict.fromkeys(pages))
            queried = requested[:READ_PAGES_LIMIT]
            rows = (
                await session.scalars(
                    select(SourcePage)
                    .where(SourcePage.source_id == source.id, SourcePage.number.in_(queried))
                    .order_by(SourcePage.number)
                )
            ).all()
            found = {row.number for row in rows}
            return SourceReadResult(
                source_id=source.id,
                filename=source.filename,
                page_count=source.page_count or 0,
                pages=tuple(
                    SourcePageView(
                        number=row.number,
                        title=row.title,
                        text=row.text,
                        notes=row.notes,
                        token_count=row.token_count,
                    )
                    for row in rows
                ),
                missing_pages=tuple(number for number in queried if number not in found),
            )

    async def attach_to_topic(
        self,
        *,
        study_id: UUID,
        user_id: UUID,
        source_id: UUID,
    ) -> SourceAttachReceipt | SourceReadError:
        async with self._session_factory() as session, session.begin():
            study = await session.scalar(
                select(Study)
                .where(Study.id == study_id, Study.user_id == user_id, Study.deleted_at.is_(None))
                .with_for_update()
            )
            if study is None:
                return SourceReadError(code="not_found", message="Study not found")
            if study.topic_id is None:
                return SourceReadError(
                    code="topic_required",
                    message="attach_source_to_topic requires the study to belong to a Topic",
                )
            source = await session.scalar(
                select(Source)
                .where(
                    Source.id == source_id,
                    Source.user_id == user_id,
                    Source.study_id == study_id,
                    Source.deleted_at.is_(None),
                )
                .with_for_update()
            )
            if source is None:
                return SourceReadError(code="not_found", message="the source is not attached to this study")
            existing = await session.scalar(
                select(Source.id).where(
                    Source.topic_id == study.topic_id,
                    Source.id != source.id,
                    Source.deleted_at.is_(None),
                )
            )
            if existing is not None:
                return SourceReadError(code="conflict", message="the Topic already holds a source in the MVP")
            source.study_id = None
            source.topic_id = study.topic_id
            return SourceAttachReceipt(source_id=source.id, topic_id=study.topic_id)

    @staticmethod
    async def _owned_ready_source(
        session: AsyncSession,
        study: Study,
        *,
        user_id: UUID,
        source_id: UUID,
    ) -> Source | None:
        ownership = [Source.study_id == study.id]
        if study.topic_id is not None:
            ownership.append(Source.topic_id == study.topic_id)
        return await session.scalar(
            select(Source).where(
                Source.id == source_id,
                Source.user_id == user_id,
                Source.status == "ready",
                Source.deleted_at.is_(None),
                or_(*ownership),
            )
        )
