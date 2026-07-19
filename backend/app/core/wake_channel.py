import asyncio
from collections.abc import AsyncIterator
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from typing import Protocol
from uuid import UUID


class StudyWakeChannel(Protocol):
    async def poke(self, study_id: UUID) -> None:
        """Wake subscribers that may have durable events to read."""


class StudyWakeSubscription(Protocol):
    async def wait(self) -> None:
        """Wait until the study may have new durable events."""


class StudyEventBus(StudyWakeChannel, Protocol):
    def subscribe(self, study_id: UUID) -> AbstractAsyncContextManager[StudyWakeSubscription]: ...


class _QueueSubscription:
    def __init__(self, queue: asyncio.Queue[None]) -> None:
        self._queue = queue

    async def wait(self) -> None:
        await self._queue.get()


class InMemoryStudyEventBus:
    def __init__(self) -> None:
        self._subscribers: dict[UUID, set[asyncio.Queue[None]]] = {}

    @asynccontextmanager
    async def subscribe(self, study_id: UUID) -> AsyncIterator[StudyWakeSubscription]:
        queue: asyncio.Queue[None] = asyncio.Queue(maxsize=1)
        subscribers = self._subscribers.setdefault(study_id, set())
        subscribers.add(queue)
        try:
            yield _QueueSubscription(queue)
        finally:
            subscribers.discard(queue)
            if not subscribers:
                self._subscribers.pop(study_id, None)

    async def poke(self, study_id: UUID) -> None:
        for queue in tuple(self._subscribers.get(study_id, ())):
            if queue.empty():
                queue.put_nowait(None)
