from datetime import UTC, datetime
from uuid import UUID, uuid4

import logfire
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.logfire import safe_exception_attributes
from app.core.wake_channel import StudyWakeChannel
from app.plans.models import Plan
from app.runs.models import RunEvent
from app.runs.support import next_event_seq, run_started_payload
from app.runs.tasks import RunControl
from app.sources.models import Source, SourceAsset, SourcePage
from app.sources.parser import ParsedSlides, ParseError, parse_source
from app.sources.service import (
    estimate_tokens,
    fail_waiting_source_run,
    source_first_waiting_run,
    source_status_payload,
)
from app.sources.storage import AssetStorage
from app.studies.models import Study


class SourceIngestionService:
    """Parse an uploaded source, then promote or fail its waiting run."""

    def __init__(
        self,
        *,
        session_factory: async_sessionmaker[AsyncSession],
        storage: AssetStorage,
        wake_channel: StudyWakeChannel,
        max_bytes: int,
        max_pages: int,
        timeout_seconds: float,
    ) -> None:
        self._session_factory = session_factory
        self._storage = storage
        self._wake_channel = wake_channel
        self._max_bytes = max_bytes
        self._max_pages = max_pages
        self._timeout_seconds = timeout_seconds

    async def run_ingestion(self, source_id: UUID, control: RunControl) -> UUID | None:
        study_id = await self._event_study_id(source_id)
        if study_id is None:
            return None
        pending_error: Exception | None = None
        with logfire.span(
            "source ingestion",
            study_id=str(study_id),
            source_id=str(source_id),
            role="source_ingestion",
        ) as span:
            try:
                started = await self._begin(source_id, study_id)
                if started is None:
                    span.set_attribute("outcome", "not_started")
                    return None
                content = started
                if control.shutdown_requested.is_set():
                    span.set_attribute("outcome", "interrupted")
                    return None
                parsed, _mime = await parse_source(
                    content,
                    max_bytes=self._max_bytes,
                    max_pages=self._max_pages,
                    timeout_seconds=self._timeout_seconds,
                )
                if control.shutdown_requested.is_set():
                    # Leave the row 'parsing' for the startup sweep, the single recovery owner.
                    span.set_attribute("outcome", "interrupted")
                    return None
                promoted = await self._succeed(source_id, study_id, parsed)
                span.set_attribute("outcome", "succeeded")
                if promoted is not None:
                    span.set_attribute("run_id", str(promoted))
                return promoted
            except ParseError as exc:
                logfire.warn("source ingestion failed", source_id=str(source_id), error_code=exc.code)
                await self._fail(source_id, study_id, exc.code)
                span.set_attribute("outcome", "failed")
                span.set_attribute("error_type", exc.code)
                return None
            except Exception as exc:
                span.set_attribute("outcome", "failed")
                span.set_attributes(dict(safe_exception_attributes(exc)))
                pending_error = exc
        assert pending_error is not None
        raise pending_error

    async def interrupt_sources(self, source_ids: set[UUID]) -> None:
        if source_ids:
            logfire.info("source ingestion left for startup recovery", count=len(source_ids))

    async def _event_study_id(self, source_id: UUID) -> UUID | None:
        async with self._session_factory() as session:
            source = await session.scalar(
                select(Source).where(
                    Source.id == source_id,
                    Source.status == "uploaded",
                    Source.deleted_at.is_(None),
                )
            )
            if source is None:
                return None
            if source.study_id is not None:
                return source.study_id
            if source.topic_id is None:
                return None
            return await session.scalar(
                select(Plan.origin_study_id).where(
                    Plan.topic_id == source.topic_id,
                    Plan.status == "accepted",
                )
            )

    async def _begin(self, source_id: UUID, study_id: UUID) -> bytes | None:
        async with self._session_factory() as session, session.begin():
            # The studies row serializes next_event_seq and must precede the source lock,
            # matching source removal and plan adoption lock order.
            study = await session.scalar(select(Study).where(Study.id == study_id).with_for_update())
            if study is None:
                return None
            source = await session.get(Source, source_id, with_for_update=True)
            if source is None or source.status != "uploaded" or source.deleted_at is not None:
                return None
            content = self._storage.read_original(source.storage_key)
            source.status = "parsing"
            await self._emit_status(session, study_id, source)
        await self._wake_channel.poke(study_id)
        return content

    async def _succeed(self, source_id: UUID, study_id: UUID, parsed: ParsedSlides) -> UUID | None:
        async with self._session_factory() as session, session.begin():
            await session.scalar(select(Study).where(Study.id == study_id).with_for_update())
            source = await session.get(Source, source_id, with_for_update=True)
            if source is None or source.status != "parsing" or source.deleted_at is not None:
                return None
            token_total = 0
            for slide in parsed.slides:
                page_tokens = estimate_tokens(slide.text)
                token_total += page_tokens
                session.add(
                    SourcePage(
                        id=uuid4(),
                        source_id=source.id,
                        number=slide.number,
                        title=None,
                        text=slide.text,
                        notes=slide.notes,
                        token_count=page_tokens,
                    )
                )
                for image in slide.images:
                    path = self._storage.store_asset(source.id, image)
                    session.add(
                        SourceAsset(
                            id=uuid4(),
                            source_id=source.id,
                            page_number=image.slide_number,
                            idx=image.image_index,
                            path=path,
                            mime=image.mime_type,
                        )
                    )
            source.status = "ready"
            source.page_count = parsed.total_slides
            source.token_count = token_total
            await self._emit_status(session, study_id, source)
            promoted = await self._promote_waiting_run(session, study_id, source.id)
        await self._wake_channel.poke(study_id)
        return promoted

    async def _fail(self, source_id: UUID, study_id: UUID, error_code: str) -> None:
        async with self._session_factory() as session, session.begin():
            await session.scalar(select(Study).where(Study.id == study_id).with_for_update())
            source = await session.get(Source, source_id, with_for_update=True)
            if source is None or source.status != "parsing" or source.deleted_at is not None:
                return
            source.status = "failed"
            source.error_code = error_code
            await self._emit_status(session, study_id, source)
            await fail_waiting_source_run(session, study_id, source.id)
        await self._wake_channel.poke(study_id)

    async def _promote_waiting_run(
        self,
        session: AsyncSession,
        study_id: UUID,
        source_id: UUID,
    ) -> UUID | None:
        queued = await source_first_waiting_run(session, study_id, source_id)
        if queued is None:
            return None
        now = datetime.now(UTC)
        queued.status = "running"
        queued.started_at = now
        event_seq = await next_event_seq(session, study_id)
        session.add(
            RunEvent(
                study_id=study_id,
                event_seq=event_seq,
                run_id=queued.id,
                kind="run.started",
                payload=run_started_payload(queued),
                created_at=now,
            )
        )
        return queued.id

    @staticmethod
    async def _emit_status(session: AsyncSession, study_id: UUID, source: Source) -> None:
        event_seq = await next_event_seq(session, study_id)
        session.add(
            RunEvent(
                study_id=study_id,
                event_seq=event_seq,
                run_id=None,
                kind="source.status",
                payload=source_status_payload(source),
                created_at=datetime.now(UTC),
            )
        )
