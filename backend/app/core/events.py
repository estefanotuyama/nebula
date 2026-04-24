from __future__ import annotations

import asyncio
import uuid
from collections.abc import AsyncGenerator


class StudyEventPublisher:
    """Sends generation events to all active SSE subscribers for a study."""

    def __init__(self, study_id: uuid.UUID, bus: InProcessStudyEventBus) -> None:
        self._study_id = study_id
        self._bus = bus

    async def publish(self, event: dict) -> None:
        await self._bus._deliver(self._study_id, event)

    def close(self) -> None:
        """Deregister this study from the active set once the pipeline finishes."""
        self._bus._finish(self._study_id)


class InProcessStudyEventBus:
    """
    In-process event bus backed by asyncio.Queue with fan-out to multiple subscribers.

    This implementation keeps everything in a single process and requires no
    external infrastructure. It is intentionally designed to be swapped out:

    To migrate to Redis pub/sub or Celery:
    - ``is_generating()``   → check a Redis key (e.g. SISMEMBER "generating" study_id)
                              or inspect the Celery task state
    - ``start_generation()`` → CELERY delay() the pipeline task; return a publisher
                               that wraps ``redis.publish(f"study:{id}", event)``
    - ``subscribe()``        → subscribe to Redis channel ``study:{id}``
                               and yield decoded JSON frames until "complete"/"error"

    The interface used by callers (``is_generating``, ``start_generation``,
    ``subscribe``, ``publisher.publish``, ``publisher.close``) stays the same.
    """

    def __init__(self) -> None:
        # Studies with a running generation task.
        self._generating: set[uuid.UUID] = set()
        # Per-study list of subscriber queues (fan-out).
        self._queues: dict[uuid.UUID, list[asyncio.Queue]] = {}

    def is_generating(self, study_id: uuid.UUID) -> bool:
        return study_id in self._generating

    def start_generation(self, study_id: uuid.UUID) -> StudyEventPublisher:
        """Mark study as generating and return a publisher for the pipeline."""
        self._generating.add(study_id)
        return StudyEventPublisher(study_id, self)

    async def subscribe(self, study_id: uuid.UUID) -> AsyncGenerator[dict, None]:
        """
        Async-iterate events for ``study_id`` until a "complete" or "error" event.

        Registers the subscriber queue before yielding so no events are missed
        even when called just before ``asyncio.create_task`` schedules the pipeline.
        """
        q: asyncio.Queue[dict] = asyncio.Queue()
        self._queues.setdefault(study_id, []).append(q)
        try:
            while True:
                event = await q.get()
                yield event
                if event["event"] in ("complete", "error"):
                    break
        finally:
            subs = self._queues.get(study_id, [])
            if q in subs:
                subs.remove(q)
            if not subs:
                self._queues.pop(study_id, None)

    async def _deliver(self, study_id: uuid.UUID, event: dict) -> None:
        """Fan-out an event to all active subscriber queues for ``study_id``."""
        for q in list(self._queues.get(study_id, [])):
            await q.put(event)

    def _finish(self, study_id: uuid.UUID) -> None:
        """Remove ``study_id`` from the active-generation set."""
        self._generating.discard(study_id)


# Module-level singleton — swap this with a Redis/Celery-backed implementation
# (e.g. from app.core.events_redis import RedisStudyEventBus).
study_event_bus = InProcessStudyEventBus()
