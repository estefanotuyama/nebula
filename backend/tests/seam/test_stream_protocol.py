import asyncio
import gc
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from uuid import UUID, uuid4

import anyio
import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker
from sqlalchemy.pool import QueuePool
from starlette.responses import StreamingResponse
from starlette.types import Message, Scope

from app.canvas.models import CanvasBlock
from app.core.exceptions import NotFoundError
from app.core.models import User
from app.core.wake_channel import InMemoryStudyEventBus, StudyWakeSubscription
from app.main import app
from app.plans.models import Plan
from app.runs.events import ChatDeltaEvent, ChatSyncEvent, DurableEvent, RunPhaseEvent, StreamResetEvent
from app.runs.live_chat import LiveChatHub
from app.runs.models import Run, RunEvent
from app.runs.stream import StudyEventStreamer
from app.runs.support import run_terminal_payload
from app.studies.models import Study, StudyMessage
from app.studies.service import get_study_restore
from app.topics.models import Topic


class GatedEventBus:
    def __init__(self) -> None:
        self._bus = InMemoryStudyEventBus()
        self.subscribed = asyncio.Event()
        self.release = asyncio.Event()

    @asynccontextmanager
    async def subscribe(self, study_id: UUID) -> AsyncIterator[StudyWakeSubscription]:
        async with self._bus.subscribe(study_id) as subscription:
            self.subscribed.set()
            await self.release.wait()
            yield subscription

    async def poke(self, study_id: UUID) -> None:
        await self._bus.poke(study_id)


def session_factory(db_session: AsyncSession) -> async_sessionmaker[AsyncSession]:
    bind = db_session.bind
    assert bind is not None
    return async_sessionmaker(bind, expire_on_commit=False)


async def seed_study(
    session: AsyncSession,
    *,
    user: User | None = None,
    active: bool = False,
    first_event_seq: int = 1,
) -> tuple[UUID, UUID, UUID]:
    now = datetime.now(UTC)
    if user is None:
        user = User()
        session.add(user)
        await session.flush()
    study = Study(
        user_id=user.id,
        title="Streaming",
        language="en",
        canvas_version=0,
        last_activity_at=now,
    )
    session.add(study)
    await session.flush()
    run = Run(
        study_id=study.id,
        run_seq=1,
        trigger="message",
        status="running" if active else "completed",
        model_messages=[],
        schema_version=1,
        started_at=now,
        completed_at=None if active else now,
    )
    session.add(run)
    await session.flush()
    session.add(
        StudyMessage(
            study_id=study.id,
            seq=1,
            run_id=run.id,
            role="user",
            content="Teach me streaming",
        )
    )
    session.add(
        RunEvent(
            study_id=study.id,
            event_seq=first_event_seq,
            run_id=run.id,
            kind="run.started",
            payload={"run_id": str(run.id), "trigger": "message", "status": "running"},
        )
    )
    user_id = user.id
    study_id = study.id
    run_id = run.id
    await session.commit()
    return user_id, study_id, run_id


def streamer(
    factory: async_sessionmaker[AsyncSession],
    bus: InMemoryStudyEventBus | GatedEventBus,
    hub: LiveChatHub,
) -> StudyEventStreamer:
    return StudyEventStreamer(
        session_factory=factory,
        event_bus=bus,
        live_chat=hub,
        heartbeat_seconds=60,
    )


async def test_stream_body_disconnect_returns_checked_out_connection(
    db_session: AsyncSession,
    caplog: pytest.LogCaptureFixture,
) -> None:
    _, study_id, _ = await seed_study(db_session)
    bind = db_session.bind
    assert isinstance(bind, AsyncEngine)
    pool = bind.pool
    assert isinstance(pool, QueuePool)
    factory = session_factory(db_session)
    body_sent = asyncio.Event()

    async def body() -> AsyncIterator[str]:
        async for _ in streamer(factory, InMemoryStudyEventBus(), LiveChatHub()).events(study_id, 0):
            yield "data: event\n\n"

    async def receive() -> Message:
        await body_sent.wait()
        return {"type": "http.disconnect"}

    async def send(message: Message) -> None:
        if message["type"] == "http.response.body" and message.get("body"):
            body_sent.set()

    with anyio.fail_after(5):
        scope: Scope = {"type": "http", "asgi": {"version": "3.0", "spec_version": "2.3"}}
        await StreamingResponse(body(), media_type="text/event-stream")(scope, receive, send)

    gc.collect()
    await asyncio.sleep(0)

    assert body_sent.is_set()
    assert pool.checkedout() == 0
    assert "non-checked-in connection" not in caplog.text
    assert "Exception terminating connection" not in caplog.text


async def test_sse_route_disconnect_returns_checked_out_connection(
    client: AsyncClient,
    db_session: AsyncSession,
    caplog: pytest.LogCaptureFixture,
) -> None:
    user = (await db_session.scalars(select(User))).one()
    _, study_id, _ = await seed_study(db_session, user=user)
    bind = db_session.bind
    assert isinstance(bind, AsyncEngine)
    pool = bind.pool
    assert isinstance(pool, QueuePool)
    body_sent = asyncio.Event()
    response_status: int | None = None
    checked_out_at_body: int | None = None
    scope: Scope = {
        "type": "http",
        "asgi": {"version": "3.0", "spec_version": "2.3"},
        "http_version": "1.1",
        "method": "GET",
        "scheme": "http",
        "path": f"/studies/{study_id}/events",
        "raw_path": f"/studies/{study_id}/events".encode(),
        "query_string": b"after=0",
        "root_path": "",
        "headers": [],
        "client": ("127.0.0.1", 1234),
        "server": ("127.0.0.1", 80),
    }

    async def receive() -> Message:
        await body_sent.wait()
        return {"type": "http.disconnect"}

    async def send(message: Message) -> None:
        nonlocal response_status, checked_out_at_body
        if message["type"] == "http.response.start":
            response_status = message["status"]
        if message["type"] == "http.response.body" and message.get("body"):
            checked_out_at_body = pool.checkedout()
            body_sent.set()

    with anyio.fail_after(5):
        await app(scope, receive, send)
    gc.collect()
    await asyncio.sleep(0)

    assert response_status == 200
    assert checked_out_at_body == 0
    assert pool.checkedout() == 0
    assert "non-checked-in connection" not in caplog.text
    assert "Exception terminating connection" not in caplog.text


async def test_event_stream_rejects_another_users_study(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    _, study_id, _ = await seed_study(db_session)
    response = await client.get(f"/studies/{study_id}/events?after=0")
    assert response.status_code == 404


async def test_reconnect_replays_exactly_after_cursor_across_runs(db_session: AsyncSession) -> None:
    _, study_id, first_run_id = await seed_study(db_session)
    factory = session_factory(db_session)
    async with factory() as session, session.begin():
        second_run = Run(
            study_id=study_id,
            run_seq=2,
            trigger="message",
            status="completed",
            model_messages=[],
            schema_version=1,
        )
        session.add(second_run)
        await session.flush()
        second_run_id = second_run.id
        session.add_all(
            [
                RunEvent(
                    study_id=study_id,
                    event_seq=2,
                    run_id=first_run_id,
                    kind="run.completed",
                    payload={"run_id": str(first_run_id), "status": "completed"},
                ),
                RunEvent(
                    study_id=study_id,
                    event_seq=3,
                    run_id=second_run_id,
                    kind="run.started",
                    payload={"run_id": str(second_run_id), "status": "running"},
                ),
                RunEvent(
                    study_id=study_id,
                    event_seq=4,
                    run_id=second_run_id,
                    kind="run.completed",
                    payload={"run_id": str(second_run_id), "status": "completed"},
                ),
            ]
        )

    window = await streamer(factory, InMemoryStudyEventBus(), LiveChatHub()).replay(study_id, 1)

    assert [event.event_seq for event in window.events] == [2, 3, 4]
    assert [event.payload["run_id"] for event in window.events] == [
        str(first_run_id),
        str(second_run_id),
        str(second_run_id),
    ]


async def test_snapshot_stream_handoff_captures_commit_between_subscribe_and_replay(
    db_session: AsyncSession,
) -> None:
    user_id, study_id, run_id = await seed_study(db_session)
    factory = session_factory(db_session)
    hub = LiveChatHub()
    restore = await get_study_restore(
        session_factory=factory,
        live_chat=hub,
        user_id=user_id,
        study_id=study_id,
    )
    bus = GatedEventBus()
    event_stream = streamer(factory, bus, hub).events(study_id, restore.stream_cursor)
    next_event = asyncio.ensure_future(anext(event_stream))
    await bus.subscribed.wait()

    async with factory() as session, session.begin():
        session.add(
            RunEvent(
                study_id=study_id,
                event_seq=restore.stream_cursor + 1,
                run_id=run_id,
                kind="run.completed",
                payload={"run_id": str(run_id), "status": "completed"},
            )
        )
    bus.release.set()

    event = await next_event
    assert isinstance(event, DurableEvent)
    assert event.event_seq == restore.stream_cursor + 1
    await event_stream.aclose()


async def test_sync_barrier_precedes_buffered_live_deltas(db_session: AsyncSession) -> None:
    _, study_id, run_id = await seed_study(db_session, active=True)
    factory = session_factory(db_session)
    hub = LiveChatHub()
    await hub.start(study_id, run_id)
    await hub.append(run_id, "First")
    await hub.append(run_id, " second")
    event_stream = streamer(factory, InMemoryStudyEventBus(), hub).events(study_id, 0)

    durable = await anext(event_stream)
    sync = await anext(event_stream)
    await hub.append(run_id, " third")
    delta = await anext(event_stream)

    assert isinstance(durable, DurableEvent)
    assert isinstance(sync, ChatSyncEvent)
    assert sync.payload.text == "First second"
    assert sync.payload.through_offset == 2
    assert sync.payload.phase == "awaiting"
    assert isinstance(delta, ChatDeltaEvent)
    assert delta.payload.offset == 3
    assert delta.payload.text == " third"
    await event_stream.aclose()


async def test_live_run_phase_streams_without_entering_the_durable_cursor(
    db_session: AsyncSession,
) -> None:
    _, study_id, run_id = await seed_study(db_session, active=True)
    factory = session_factory(db_session)
    hub = LiveChatHub()
    await hub.start(study_id, run_id)
    event_stream = streamer(factory, InMemoryStudyEventBus(), hub).events(study_id, 0)

    await anext(event_stream)
    await anext(event_stream)
    await hub.set_phase(run_id, "thinking")
    phase = await anext(event_stream)

    assert isinstance(phase, RunPhaseEvent)
    assert phase.payload.run_id == run_id
    assert phase.payload.phase == "thinking"
    assert not hasattr(phase, "event_seq")
    await event_stream.aclose()


async def test_restore_derives_action_chips_from_accepted_plan_state(
    db_session: AsyncSession,
) -> None:
    user_id, study_id, _ = await seed_study(db_session)
    factory = session_factory(db_session)
    async with factory() as session, session.begin():
        topic = Topic(user_id=user_id, name="Transactions", goal="Master transactions")
        session.add(topic)
        await session.flush()
        topic_id = topic.id
        study = await session.get(Study, study_id)
        assert study is not None
        study.topic_id = topic_id
        session.add(
            Plan(
                origin_study_id=study_id,
                topic_id=topic_id,
                status="accepted",
                latest_version=1,
            )
        )

    restore = await get_study_restore(
        session_factory=factory,
        live_chat=LiveChatHub(),
        user_id=user_id,
        study_id=study_id,
    )

    assert restore.action_chips[0].kind == "start_first_lesson"
    assert restore.action_chips[0].target_id == topic_id


async def test_restore_groups_persisted_tool_activity_by_run(
    db_session: AsyncSession,
) -> None:
    user_id, study_id, run_id = await seed_study(db_session)
    factory = session_factory(db_session)
    async with factory() as session, session.begin():
        session.add(
            StudyMessage(
                study_id=study_id,
                seq=2,
                run_id=run_id,
                role="assistant",
                content="A durable answer",
            )
        )
        session.add_all(
            [
                RunEvent(
                    study_id=study_id,
                    event_seq=2,
                    run_id=run_id,
                    kind="tool.activity",
                    payload={"run_id": str(run_id), "tool_name": "compose_canvas"},
                ),
                RunEvent(
                    study_id=study_id,
                    event_seq=3,
                    run_id=run_id,
                    kind="tool.activity",
                    payload={"run_id": str(run_id), "tool_name": "mark_coverage"},
                ),
            ]
        )

    restore = await get_study_restore(
        session_factory=factory,
        live_chat=LiveChatHub(),
        user_id=user_id,
        study_id=study_id,
    )

    assert len(restore.tool_activity) == 1
    assert restore.tool_activity[0].run_id == run_id
    assert [step.tool_name for step in restore.tool_activity[0].steps] == [
        "compose_canvas",
        "mark_coverage",
    ]
    assert [step.event_seq for step in restore.tool_activity[0].steps] == [2, 3]


async def test_restore_retains_latest_failed_run_and_committed_work(
    db_session: AsyncSession,
) -> None:
    user_id, study_id, run_id = await seed_study(db_session)
    factory = session_factory(db_session)
    async with factory() as session, session.begin():
        run = await session.get(Run, run_id)
        assert run is not None
        run.status = "failed"
        run.error_code = "interrupted"
        run.error_detail = "The run was interrupted by a process restart."
        session.add(
            StudyMessage(
                study_id=study_id,
                seq=2,
                run_id=run_id,
                role="assistant",
                content="A partial committed answer",
            )
        )
        session.add(
            CanvasBlock(
                study_id=study_id,
                position=0,
                type="text",
                revision=1,
                status="active",
                semantic_label="Partial explanation",
                payload={"style": "body", "content": "Durable canvas content"},
                source_refs=[],
            )
        )
        session.add(
            RunEvent(
                study_id=study_id,
                event_seq=2,
                run_id=run_id,
                kind="run.failed",
                payload=run_terminal_payload(run, status="failed"),
            )
        )

    restore = await get_study_restore(
        session_factory=factory,
        live_chat=LiveChatHub(),
        user_id=user_id,
        study_id=study_id,
    )

    assert restore.run_error is not None
    assert restore.run_error.model_dump(mode="json") == {
        "run_id": str(run_id),
        "code": "interrupted",
        "message": "The run was interrupted by a process restart.",
    }
    assert restore.stream_cursor == 2
    assert [message.content for message in restore.messages] == [
        "Teach me streaming",
        "A partial committed answer",
    ]
    assert [block.payload for block in restore.blocks] == [
        {"style": "body", "content": "Durable canvas content"}
    ]
    with pytest.raises(NotFoundError):
        await get_study_restore(
            session_factory=factory,
            live_chat=LiveChatHub(),
            user_id=uuid4(),
            study_id=study_id,
        )


async def test_restore_http_exposes_public_failure_fields(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    user = (await db_session.scalars(select(User))).one()
    _, study_id, run_id = await seed_study(db_session, user=user)
    run = await db_session.get(Run, run_id)
    assert run is not None
    run.status = "failed"
    run.error_code = "interrupted"
    run.error_detail = "The run was interrupted by a process restart."
    await db_session.commit()

    response = await client.get(f"/studies/{study_id}")

    assert response.status_code == 200
    assert response.json()["run_error"] == {
        "run_id": str(run_id),
        "code": "interrupted",
        "message": "The run was interrupted by a process restart.",
    }


@pytest.mark.parametrize("newer_status", ["queued", "running", "completed", "cancelled"])
async def test_restore_does_not_resurrect_older_run_failure(
    db_session: AsyncSession,
    newer_status: str,
) -> None:
    user_id, study_id, run_id = await seed_study(db_session)
    factory = session_factory(db_session)
    async with factory() as session, session.begin():
        failed_run = await session.get(Run, run_id)
        assert failed_run is not None
        failed_run.status = "failed"
        failed_run.error_code = "interrupted"
        failed_run.error_detail = "The run was interrupted."
        session.add(
            Run(
                study_id=study_id,
                run_seq=2,
                trigger="message",
                status=newer_status,
                model_messages=[],
                schema_version=1,
            )
        )

    restore = await get_study_restore(
        session_factory=factory,
        live_chat=LiveChatHub(),
        user_id=user_id,
        study_id=study_id,
    )

    assert restore.run_error is None


async def test_commit_without_wake_is_healed_by_reconnect(db_session: AsyncSession) -> None:
    _, study_id, run_id = await seed_study(db_session)
    factory = session_factory(db_session)
    async with factory() as session, session.begin():
        session.add(
            RunEvent(
                study_id=study_id,
                event_seq=2,
                run_id=run_id,
                kind="run.completed",
                payload={"run_id": str(run_id), "status": "completed"},
            )
        )

    window = await streamer(factory, InMemoryStudyEventBus(), LiveChatHub()).replay(study_id, 1)
    assert [event.event_seq for event in window.events] == [2]


async def test_cursor_below_retention_emits_stream_reset(db_session: AsyncSession) -> None:
    _, study_id, _ = await seed_study(db_session, first_event_seq=5)
    factory = session_factory(db_session)
    event_stream = streamer(factory, InMemoryStudyEventBus(), LiveChatHub()).events(study_id, 0)

    event = await anext(event_stream)
    assert isinstance(event, StreamResetEvent)
    assert event.payload.minimum_cursor == 4
    await event_stream.aclose()
