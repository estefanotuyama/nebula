import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from uuid import UUID

from app.runs.events import RunPhase


@dataclass(frozen=True)
class ChatFragment:
    offset: int
    text: str


@dataclass(frozen=True)
class ChatSnapshot:
    run_id: UUID
    text: str
    through_offset: int
    fragments: tuple[ChatFragment, ...]
    phase: RunPhase


@dataclass
class _RunChatState:
    run_id: UUID
    text: str = ""
    fragments: list[ChatFragment] = field(default_factory=list)
    phase: RunPhase = "awaiting"


class LiveChatSubscription:
    def __init__(self, queue: asyncio.Queue[None]) -> None:
        self._queue = queue

    async def wait(self) -> None:
        await self._queue.get()


class LiveChatHub:
    def __init__(self) -> None:
        self._states: dict[UUID, _RunChatState] = {}
        self._study_by_run: dict[UUID, UUID] = {}
        self._subscribers: dict[UUID, set[asyncio.Queue[None]]] = {}

    @asynccontextmanager
    async def subscribe(self, study_id: UUID) -> AsyncIterator[LiveChatSubscription]:
        queue: asyncio.Queue[None] = asyncio.Queue(maxsize=1)
        subscribers = self._subscribers.setdefault(study_id, set())
        subscribers.add(queue)
        try:
            yield LiveChatSubscription(queue)
        finally:
            subscribers.discard(queue)
            if not subscribers:
                self._subscribers.pop(study_id, None)

    async def start(self, study_id: UUID, run_id: UUID) -> None:
        self._states[run_id] = _RunChatState(run_id=run_id)
        self._study_by_run[run_id] = study_id
        self._notify(study_id)

    async def append(self, run_id: UUID, text: str) -> ChatFragment:
        state = self._states[run_id]
        fragment = ChatFragment(offset=len(state.fragments) + 1, text=text)
        state.fragments.append(fragment)
        state.text += text
        self._notify(self._study_by_run[run_id])
        return fragment

    async def set_phase(self, run_id: UUID, phase: RunPhase) -> None:
        state = self._states[run_id]
        if state.phase == phase:
            return
        state.phase = phase
        self._notify(self._study_by_run[run_id])

    async def finish(self, run_id: UUID) -> None:
        study_id = self._study_by_run.pop(run_id, None)
        self._states.pop(run_id, None)
        if study_id is not None:
            self._notify(study_id)

    def snapshot(self, run_id: UUID) -> ChatSnapshot:
        state = self._states.get(run_id)
        if state is None:
            return ChatSnapshot(
                run_id=run_id,
                text="",
                through_offset=0,
                fragments=(),
                phase="awaiting",
            )
        return ChatSnapshot(
            run_id=run_id,
            text=state.text,
            through_offset=len(state.fragments),
            fragments=tuple(state.fragments),
            phase=state.phase,
        )

    def _notify(self, study_id: UUID) -> None:
        for queue in tuple(self._subscribers.get(study_id, ())):
            if queue.empty():
                queue.put_nowait(None)
