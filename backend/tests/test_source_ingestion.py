import asyncio
import json
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest
from logfire.testing import CaptureLogfire
from sqlalchemy import event, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.models import User
from app.core.wake_channel import InMemoryStudyEventBus
from app.runs.commands import RunCommands
from app.runs.live_chat import LiveChatHub
from app.runs.models import Run, RunEvent
from app.runs.schemas import SendMessageCommand
from app.runs.tasks import RunControl
from app.sources.ingestion import SourceIngestionService
from app.sources.models import Source, SourceAsset, SourcePage
from app.sources.parser import parse_source
from app.sources.service import (
    SourceService,
    prepare_source,
    remove_source_from_study,
    set_source_deleted,
)
from app.sources.storage import AssetStorage
from app.studies.models import Study
from app.studies.projection import build_study_projection
from app.studies.service import get_study_restore
from app.topics.models import Topic
from tests.fixtures.decks import synthetic_pptx

MAX_BYTES = 50 * 1024 * 1024


def _factory(db_session: AsyncSession) -> async_sessionmaker[AsyncSession]:
    bind = db_session.bind
    assert bind is not None
    return async_sessionmaker(bind, expire_on_commit=False)


async def _user(factory: async_sessionmaker[AsyncSession]) -> UUID:
    async with factory() as session, session.begin():
        user = User()
        session.add(user)
        await session.flush()
        return user.id


def _ingestion(
    factory: async_sessionmaker[AsyncSession],
    storage: AssetStorage,
    bus: InMemoryStudyEventBus,
    *,
    max_pages: int = 300,
) -> SourceIngestionService:
    return SourceIngestionService(
        session_factory=factory,
        storage=storage,
        wake_channel=bus,
        max_bytes=MAX_BYTES,
        max_pages=max_pages,
        timeout_seconds=30.0,
    )


async def _create_source_first_study(
    factory: async_sessionmaker[AsyncSession],
    storage: AssetStorage,
    bus: InMemoryStudyEventBus,
    user_id: UUID,
    *,
    message: str | None = "teach me this deck",
    filename: str = "deck.pptx",
) -> tuple[UUID, UUID, UUID | None]:
    study_id = uuid4()
    source = prepare_source(
        storage,
        user_id=user_id,
        study_id=study_id,
        filename=filename,
        content=synthetic_pptx(),
        max_bytes=MAX_BYTES,
    )
    commands = RunCommands(session_factory=factory, wake_channel=bus)
    created = await commands.create_study_with_source(
        study_id=study_id,
        user_id=user_id,
        message=message,
        source=source,
    )
    return created.study_id, created.source_id, created.run_id


async def test_ingestion_records_pages_assets_and_ready_status(db_session: AsyncSession, tmp_path) -> None:
    factory = _factory(db_session)
    storage = AssetStorage(str(tmp_path))
    bus = InMemoryStudyEventBus()
    user_id = await _user(factory)
    study_id, source_id, _run_id = await _create_source_first_study(
        factory, storage, bus, user_id, message=None
    )

    promoted = await _ingestion(factory, storage, bus).run_ingestion(source_id, RunControl())

    assert promoted is None
    async with factory() as session:
        source = await session.get(Source, source_id)
        pages = (await session.scalars(select(SourcePage).where(SourcePage.source_id == source_id))).all()
        assets = (await session.scalars(select(SourceAsset).where(SourceAsset.source_id == source_id))).all()
        statuses = (
            await session.scalars(
                select(RunEvent.payload)
                .where(RunEvent.study_id == study_id, RunEvent.kind == "source.status")
                .order_by(RunEvent.event_seq)
            )
        ).all()
        assert source is not None and source.status == "ready"
        assert source.page_count == 3
        assert source.token_count is not None and source.token_count > 0
        assert len(pages) == 3
        assert all(page.token_count > 0 for page in pages if page.text)
        assert len(assets) == 1 and assets[0].mime == "image/png"
    assert [payload["status"] for payload in statuses] == ["parsing", "ready"]
    assert {payload["scope"] for payload in statuses} == {"study"}


async def test_removal_during_ingestion_cannot_publish_a_late_ready_status(
    db_session: AsyncSession,
    tmp_path,
    monkeypatch,
) -> None:
    factory = _factory(db_session)
    storage = AssetStorage(str(tmp_path))
    bus = InMemoryStudyEventBus()
    user_id = await _user(factory)
    study_id, source_id, run_id = await _create_source_first_study(factory, storage, bus, user_id)
    assert run_id is not None
    parsed = await parse_source(
        synthetic_pptx(),
        max_bytes=MAX_BYTES,
        max_pages=300,
        timeout_seconds=30.0,
    )
    parsing = asyncio.Event()
    finish = asyncio.Event()

    async def delayed_parse(*args, **kwargs):
        parsing.set()
        await finish.wait()
        return parsed

    monkeypatch.setattr("app.sources.ingestion.parse_source", delayed_parse)
    task = asyncio.create_task(_ingestion(factory, storage, bus).run_ingestion(source_id, RunControl()))
    await parsing.wait()

    receipt = await remove_source_from_study(
        session_factory=factory,
        wake_channel=bus,
        user_id=user_id,
        study_id=study_id,
        source_id=source_id,
    )
    hidden = await get_study_restore(
        session_factory=factory,
        live_chat=LiveChatHub(),
        user_id=user_id,
        study_id=study_id,
    )
    assert hidden.sources == ()
    async with factory() as session, session.begin():
        await set_source_deleted(
            session=session,
            user_id=user_id,
            source_id=source_id,
            deleted=False,
        )
    restored = await get_study_restore(
        session_factory=factory,
        live_chat=LiveChatHub(),
        user_id=user_id,
        study_id=study_id,
    )
    assert [(source.status, source.error_code) for source in restored.sources] == [("failed", "removed")]
    finish.set()

    assert receipt.deleted is True
    assert await task is None
    async with factory() as session:
        source = await session.get(Source, source_id)
        run = await session.get(Run, run_id)
        events = (
            await session.scalars(
                select(RunEvent).where(RunEvent.study_id == study_id).order_by(RunEvent.event_seq)
            )
        ).all()
    assert source is not None and source.deleted_at is None and source.status == "failed"
    assert run is not None and run.status == "failed" and run.completed_at is not None
    lifecycle_events = [event for event in events if event.kind != "chat.message"]
    assert [event.kind for event in lifecycle_events] == ["source.status", "source.removed", "run.failed"]
    assert lifecycle_events[0].payload["status"] == "parsing"


async def test_ingestion_lifecycle_excludes_source_identity_content(
    db_session: AsyncSession,
    tmp_path,
    capfire: CaptureLogfire,
) -> None:
    secret = "private-source-sentinel-291f"
    factory = _factory(db_session)
    storage = AssetStorage(str(tmp_path))
    bus = InMemoryStudyEventBus()
    user_id = await _user(factory)
    study_id, source_id, run_id = await _create_source_first_study(
        factory,
        storage,
        bus,
        user_id,
        filename=f"{secret}.pptx",
    )
    assert run_id is not None

    promoted = await _ingestion(factory, storage, bus).run_ingestion(source_id, RunControl())

    spans = capfire.exporter.exported_spans_as_dict(parse_json_attributes=True)
    lifecycle = next(span for span in spans if span["name"] == "source ingestion")
    assert promoted == run_id
    assert lifecycle["attributes"]["study_id"] == str(study_id)
    assert lifecycle["attributes"]["source_id"] == str(source_id)
    assert lifecycle["attributes"]["run_id"] == str(run_id)
    assert lifecycle["attributes"]["outcome"] == "succeeded"
    exported = json.dumps(
        {
            "spans": spans,
            "logs": [record.to_json() for record in capfire.log_exporter.get_finished_logs()],
        }
    )
    assert secret not in exported


async def test_ingestion_start_locks_the_study_before_allocating_event_seq(
    db_session: AsyncSession, tmp_path
) -> None:
    # Uploading a deck mid-lesson runs ingestion beside an active run. next_event_seq is a plain
    # max(event_seq)+1, so the studies row lock is the only thing serializing two writers; without
    # it the parsing event can allocate a seq a concurrent canvas patch has already taken, and the
    # loser of the unique index either strands the deck or fails the run.
    #
    # Asserting on statement order rather than on a race: the run_events insert takes a foreign-key
    # KEY SHARE lock on the studies row, so a concurrent writer blocks at the insert either way and
    # a timing test cannot tell the two apart. What actually differs is whether the seq was read
    # before or after the lock was taken.
    bind = db_session.bind
    assert bind is not None
    statements: list[str] = []

    def record(conn, cursor, statement, parameters, context, executemany) -> None:
        statements.append(" ".join(statement.split()).lower())

    factory = _factory(db_session)
    storage = AssetStorage(str(tmp_path))
    bus = InMemoryStudyEventBus()
    user_id = await _user(factory)
    _study_id, source_id, _run_id = await _create_source_first_study(
        factory, storage, bus, user_id, message=None
    )

    event.listen(bind.sync_engine, "before_cursor_execute", record)
    try:
        await _ingestion(factory, storage, bus).run_ingestion(source_id, RunControl())
    finally:
        event.remove(bind.sync_engine, "before_cursor_execute", record)

    first_seq_read = next(index for index, sql in enumerate(statements) if "max(run_events.event_seq)" in sql)
    study_locks = [
        index for index, sql in enumerate(statements) if "from studies" in sql and "for update" in sql
    ]
    source_locks = [
        index for index, sql in enumerate(statements) if "from sources" in sql and "for update" in sql
    ]

    assert study_locks, "ingestion never locked the studies row"
    assert source_locks, "ingestion never locked the sources row"
    assert study_locks[0] < source_locks[0], "ingestion locked the source before its owning study"
    assert study_locks[0] < first_seq_read, (
        "event_seq was allocated before the studies row was locked, so a concurrent "
        "run_events writer can be handed the same sequence number"
    )


async def test_source_first_run_promotes_once_on_ready(db_session: AsyncSession, tmp_path) -> None:
    factory = _factory(db_session)
    storage = AssetStorage(str(tmp_path))
    bus = InMemoryStudyEventBus()
    user_id = await _user(factory)
    study_id, source_id, run_id = await _create_source_first_study(factory, storage, bus, user_id)
    assert run_id is not None

    async with factory() as session:
        assert await build_study_projection(session, run_id=run_id, system_prompt="x") is None

    ingestion = _ingestion(factory, storage, bus)
    promoted = await ingestion.run_ingestion(source_id, RunControl())
    again = await ingestion.run_ingestion(source_id, RunControl())

    assert promoted == run_id
    assert again is None
    async with factory() as session:
        run = await session.get(Run, run_id)
        assert run is not None and run.status == "running"
        started = (
            await session.scalars(
                select(RunEvent).where(RunEvent.study_id == study_id, RunEvent.kind == "run.started")
            )
        ).all()
        assert len(started) == 1
        projection = await build_study_projection(session, run_id=run_id, system_prompt="x")
        assert projection is not None
        manifest = projection.snapshot.source_manifest
        assert len(manifest) == 1 and manifest[0].status == "ready"


async def test_a_later_source_cannot_settle_the_source_first_run(
    db_session: AsyncSession,
    tmp_path,
) -> None:
    factory = _factory(db_session)
    storage = AssetStorage(str(tmp_path))
    bus = InMemoryStudyEventBus()
    user_id = await _user(factory)
    study_id, first_source_id, run_id = await _create_source_first_study(
        factory,
        storage,
        bus,
        user_id,
    )
    assert run_id is not None
    async with factory() as session:
        first = await session.get(Source, first_source_id)
        assert first is not None
        later_at = first.created_at + timedelta(seconds=1)
    later = prepare_source(
        storage,
        user_id=user_id,
        study_id=study_id,
        filename="supplemental.pptx",
        content=synthetic_pptx(),
        max_bytes=MAX_BYTES,
    )
    later.created_at = later_at
    later.updated_at = later_at
    later_source_id = await RunCommands(
        session_factory=factory,
        wake_channel=bus,
    ).attach_source(user_id=user_id, study_id=study_id, source=later)

    assert await _ingestion(factory, storage, bus).run_ingestion(later_source_id, RunControl()) is None
    async with factory() as session:
        run = await session.get(Run, run_id)
    assert run is not None and run.status == "queued"

    await remove_source_from_study(
        session_factory=factory,
        wake_channel=bus,
        user_id=user_id,
        study_id=study_id,
        source_id=later_source_id,
    )
    async with factory() as session:
        run = await session.get(Run, run_id)
    assert run is not None and run.status == "queued"

    assert await _ingestion(factory, storage, bus).run_ingestion(first_source_id, RunControl()) == run_id
    async with factory() as session:
        run = await session.get(Run, run_id)
    assert run is not None and run.status == "running"


async def test_ingestion_failure_fails_the_run_and_leaves_the_study_usable(
    db_session: AsyncSession, tmp_path
) -> None:
    factory = _factory(db_session)
    storage = AssetStorage(str(tmp_path))
    bus = InMemoryStudyEventBus()
    user_id = await _user(factory)
    study_id, source_id, run_id = await _create_source_first_study(factory, storage, bus, user_id)
    assert run_id is not None

    promoted = await _ingestion(factory, storage, bus, max_pages=1).run_ingestion(source_id, RunControl())

    assert promoted is None
    async with factory() as session:
        source = await session.get(Source, source_id)
        run = await session.get(Run, run_id)
        failed_status = (
            await session.scalars(
                select(RunEvent.payload)
                .where(RunEvent.study_id == study_id, RunEvent.kind == "source.status")
                .order_by(RunEvent.event_seq.desc())
            )
        ).first()
        assert source is not None and source.status == "failed" and source.error_code == "too_many_pages"
        assert run is not None and run.status == "failed" and run.error_code == "source_ingestion_failed"
        assert failed_status is not None and failed_status["status"] == "failed"

    commands = RunCommands(session_factory=factory, wake_channel=bus)
    submitted = await commands.send_message(
        user_id=user_id,
        study_id=study_id,
        command=SendMessageCommand(content="teach me without the deck", client_message_id=uuid4()),
    )
    assert submitted.start_run_id is not None


def _ready_source(user_id: UUID, study_id: UUID) -> Source:
    return Source(
        user_id=user_id,
        study_id=study_id,
        filename="deck.pptx",
        storage_key=f"sources/{study_id}/original.pptx",
        mime="application/vnd.openxmlformats-officedocument.presentationml.presentation",
        bytes=1,
        content_hash="hash",
        status="ready",
        page_count=1,
    )


async def test_attach_source_to_topic_moves_multiple_sources(db_session: AsyncSession, tmp_path) -> None:
    factory = _factory(db_session)
    storage = AssetStorage(str(tmp_path))
    now = datetime.now(UTC)
    async with factory() as session, session.begin():
        user = User()
        session.add(user)
        await session.flush()
        topic = Topic(user_id=user.id, name="Optics", goal="Understand lenses")
        session.add(topic)
        await session.flush()
        study = Study(
            user_id=user.id,
            topic_id=topic.id,
            title="Lesson",
            language="en",
            canvas_version=0,
            last_activity_at=now,
        )
        session.add(study)
        await session.flush()
        first = _ready_source(user.id, study.id)
        session.add(first)
        await session.flush()
        user_id, study_id, topic_id, first_id = user.id, study.id, topic.id, first.id

    service = SourceService(session_factory=factory, storage=storage, grounding_token_budget=12_000)
    receipt = await service.attach_to_topic(study_id=study_id, user_id=user_id, source_id=first_id)
    assert receipt.kind == "source_attached"
    async with factory() as session:
        moved = await session.get(Source, first_id)
        assert moved is not None and moved.study_id is None and moved.topic_id == topic_id

    async with factory() as session, session.begin():
        second = _ready_source(user_id, study_id)
        session.add(second)
        await session.flush()
        second_id = second.id
    second_receipt = await service.attach_to_topic(
        study_id=study_id,
        user_id=user_id,
        source_id=second_id,
    )
    assert second_receipt.kind == "source_attached"
    async with factory() as session:
        moved = await session.get(Source, second_id)
        assert moved is not None and moved.study_id is None and moved.topic_id == topic_id

    turn = await RunCommands(session_factory=factory, wake_channel=InMemoryStudyEventBus()).send_message(
        user_id=user_id,
        study_id=study_id,
        command=SendMessageCommand(
            content="Use both", source_ids=(first_id, second_id), client_message_id=uuid4()
        ),
    )
    restored = await get_study_restore(
        session_factory=factory, live_chat=LiveChatHub(), user_id=user_id, study_id=study_id
    )
    attributed = next(message for message in restored.messages if message.id == turn.receipt.message_id)
    assert [attachment.id for attachment in attributed.attachments] == [first_id, second_id]


async def test_topic_source_removal_updates_every_open_study_stream(
    db_session: AsyncSession, tmp_path
) -> None:
    factory = _factory(db_session)
    bus = InMemoryStudyEventBus()
    async with factory() as session, session.begin():
        user = User()
        session.add(user)
        await session.flush()
        topic = Topic(user_id=user.id, name="Optics", goal="Understand lenses")
        session.add(topic)
        await session.flush()
        first = Study(
            user_id=user.id,
            topic_id=topic.id,
            title="First",
            language="en",
            canvas_version=0,
            last_activity_at=datetime.now(UTC),
        )
        second = Study(
            user_id=user.id,
            topic_id=topic.id,
            title="Second",
            language="en",
            canvas_version=0,
            last_activity_at=datetime.now(UTC),
        )
        session.add_all((first, second))
        await session.flush()
        source = _ready_source(user.id, first.id)
        session.add(source)
        await session.flush()
        user_id, first_id, second_id, source_id = user.id, first.id, second.id, source.id

    service = SourceService(
        session_factory=factory, storage=AssetStorage(str(tmp_path)), grounding_token_budget=12_000
    )
    await service.attach_to_topic(study_id=first_id, user_id=user_id, source_id=source_id)
    submitted = await RunCommands(session_factory=factory, wake_channel=bus).send_message(
        user_id=user_id,
        study_id=second_id,
        command=SendMessageCommand(content="Read this", source_ids=(source_id,), client_message_id=uuid4()),
    )
    await remove_source_from_study(
        session_factory=factory,
        wake_channel=bus,
        user_id=user_id,
        study_id=first_id,
        source_id=source_id,
    )
    async with factory() as session:
        events = (await session.scalars(select(RunEvent).where(RunEvent.kind == "source.removed"))).all()
    assert {event.study_id for event in events} == {first_id, second_id}
    assert all(event.payload == {"source_id": str(source_id), "scope": "topic"} for event in events)
    restored = await get_study_restore(
        session_factory=factory, live_chat=LiveChatHub(), user_id=user_id, study_id=second_id
    )
    attributed = next(message for message in restored.messages if message.id == submitted.receipt.message_id)
    assert [(attachment.filename, attachment.removed) for attachment in attributed.attachments] == [
        ("deck.pptx", True)
    ]


@pytest.mark.parametrize("status", ["uploaded", "parsing"])
async def test_attach_source_to_topic_requires_a_ready_source(
    db_session: AsyncSession,
    tmp_path,
    status: str,
) -> None:
    factory = _factory(db_session)
    storage = AssetStorage(str(tmp_path))
    now = datetime.now(UTC)
    async with factory() as session, session.begin():
        user = User()
        session.add(user)
        await session.flush()
        topic = Topic(user_id=user.id, name="Optics", goal="Understand lenses")
        session.add(topic)
        await session.flush()
        study = Study(
            user_id=user.id,
            topic_id=topic.id,
            title="Lesson",
            language="en",
            canvas_version=0,
            last_activity_at=now,
        )
        session.add(study)
        await session.flush()
        source = _ready_source(user.id, study.id)
        source.status = status
        session.add(source)
        await session.flush()
        user_id, study_id, source_id = user.id, study.id, source.id

    result = await SourceService(
        session_factory=factory,
        storage=storage,
        grounding_token_budget=12_000,
    ).attach_to_topic(study_id=study_id, user_id=user_id, source_id=source_id)

    assert result.kind == "tool_error"
    assert result.code == "source_not_ready"
    async with factory() as session:
        unchanged = await session.get(Source, source_id)
    assert unchanged is not None and unchanged.study_id == study_id and unchanged.topic_id is None
