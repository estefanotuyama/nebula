import asyncio
from collections.abc import AsyncGenerator
from dataclasses import dataclass
from typing import cast
from uuid import UUID

import anyio
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.wake_channel import StudyEventBus, StudyWakeSubscription
from app.runs.events import (
    ChatDeltaEvent,
    ChatDeltaPayload,
    ChatSyncEvent,
    ChatSyncPayload,
    DurableEvent,
    HeartbeatEvent,
    RunPhase,
    RunPhaseEvent,
    RunPhasePayload,
    StreamResetEvent,
    StreamResetPayload,
    StudyStreamEvent,
    durable_event,
)
from app.runs.live_chat import LiveChatHub, LiveChatSubscription
from app.runs.models import Run, RunEvent


@dataclass(frozen=True)
class ReplayWindow:
    retention_floor: int | None
    events: tuple[DurableEvent, ...]


class StudyEventStreamer:
    def __init__(
        self,
        *,
        session_factory: async_sessionmaker[AsyncSession],
        event_bus: StudyEventBus,
        live_chat: LiveChatHub,
        heartbeat_seconds: float,
    ) -> None:
        self._session_factory = session_factory
        self._event_bus = event_bus
        self._live_chat = live_chat
        self._heartbeat_seconds = heartbeat_seconds

    async def replay(self, study_id: UUID, after: int) -> ReplayWindow:
        retention_floor: int | None = None
        rows: tuple[RunEvent, ...] = ()
        with anyio.CancelScope(shield=True):
            async with self._session_factory() as session:
                retention_floor = await session.scalar(
                    select(func.min(RunEvent.event_seq)).where(RunEvent.study_id == study_id)
                )
                rows = tuple(
                    (
                        await session.scalars(
                            select(RunEvent)
                            .where(RunEvent.study_id == study_id, RunEvent.event_seq > after)
                            .order_by(RunEvent.event_seq)
                        )
                    ).all()
                )
        return ReplayWindow(
            retention_floor=cast(int | None, retention_floor),
            events=tuple(durable_event(row) for row in rows),
        )

    async def events(self, study_id: UUID, after: int) -> AsyncGenerator[StudyStreamEvent, None]:
        async with (
            self._event_bus.subscribe(study_id) as durable_subscription,
            self._live_chat.subscribe(study_id) as live_subscription,
        ):
            window = await self.replay(study_id, after)
            if window.retention_floor is not None and after < window.retention_floor - 1:
                yield StreamResetEvent(
                    payload=StreamResetPayload(
                        reason="cursor_below_retention",
                        minimum_cursor=window.retention_floor - 1,
                    )
                )
                return

            high_water = after
            for event in window.events:
                high_water = event.event_seq
                yield event

            live_run_id: UUID | None = None
            live_offset = 0
            live_phase: RunPhase | None = None
            active_run_id = await self._active_run_id(study_id, through_event_seq=high_water)
            if active_run_id is not None:
                snapshot = self._live_chat.snapshot(active_run_id)
                live_run_id = active_run_id
                live_offset = snapshot.through_offset
                live_phase = snapshot.phase
                yield ChatSyncEvent(
                    payload=ChatSyncPayload(
                        run_id=active_run_id,
                        text=snapshot.text,
                        through_offset=snapshot.through_offset,
                        phase=snapshot.phase,
                    )
                )

            while True:
                window = await self.replay(study_id, high_water)
                for event in window.events:
                    high_water = event.event_seq
                    yield event

                active_run_id = await self._active_run_id(
                    study_id,
                    through_event_seq=high_water,
                )
                if active_run_id != live_run_id:
                    live_run_id = active_run_id
                    live_offset = 0
                    live_phase = None
                    if active_run_id is not None:
                        snapshot = self._live_chat.snapshot(active_run_id)
                        live_offset = snapshot.through_offset
                        live_phase = snapshot.phase
                        yield ChatSyncEvent(
                            payload=ChatSyncPayload(
                                run_id=active_run_id,
                                text=snapshot.text,
                                through_offset=snapshot.through_offset,
                                phase=snapshot.phase,
                            )
                        )
                elif active_run_id is not None:
                    snapshot = self._live_chat.snapshot(active_run_id)
                    if snapshot.phase != live_phase:
                        live_phase = snapshot.phase
                        yield RunPhaseEvent(
                            payload=RunPhasePayload(
                                run_id=active_run_id,
                                phase=snapshot.phase,
                            )
                        )
                    for fragment in snapshot.fragments:
                        if fragment.offset <= live_offset:
                            continue
                        yield ChatDeltaEvent(
                            payload=ChatDeltaPayload(
                                run_id=active_run_id,
                                offset=fragment.offset,
                                text=fragment.text,
                            )
                        )
                        live_offset = fragment.offset

                woke = await _wait_for_wake(
                    durable_subscription,
                    live_subscription,
                    wait_seconds=self._heartbeat_seconds,
                )
                if not woke:
                    yield HeartbeatEvent()

    async def _active_run_id(self, study_id: UUID, *, through_event_seq: int) -> UUID | None:
        with anyio.CancelScope(shield=True):
            async with self._session_factory() as session:
                return await session.scalar(
                    select(Run.id)
                    .join(
                        RunEvent,
                        (RunEvent.run_id == Run.id) & (RunEvent.kind == "run.started"),
                    )
                    .where(
                        Run.study_id == study_id,
                        Run.status.in_(("running", "cancel_requested")),
                        RunEvent.event_seq <= through_event_seq,
                    )
                    .order_by(Run.run_seq)
                    .limit(1)
                )


async def _wait_for_wake(
    durable: StudyWakeSubscription,
    live: LiveChatSubscription,
    *,
    wait_seconds: float,
) -> bool:
    tasks = {asyncio.create_task(durable.wait()), asyncio.create_task(live.wait())}
    try:
        done, _ = await asyncio.wait(
            tasks,
            timeout=wait_seconds,
            return_when=asyncio.FIRST_COMPLETED,
        )
        return bool(done)
    finally:
        for task in tasks:
            if not task.done():
                task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
