from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings
from app.core.wake_channel import InMemoryStudyEventBus
from app.memory.schemas import MemoryUndoReceipt
from app.plans.schemas import AdoptionReceipt, LessonLaunch, TopicStudyReceipt
from app.runs.executor import FakeRunExecutor, PydanticRunExecutor, RunExecutor
from app.runs.lifecycle import RunLifecycle
from app.runs.live_chat import LiveChatHub
from app.runs.recovery import startup_sweep
from app.runs.schemas import (
    CancelRunReceipt,
    InteractionReceipt,
    MessageReceipt,
    SendMessageCommand,
    SubmitInteractionCommand,
)
from app.runs.stream import StudyEventStreamer
from app.runs.tasks import RunControl, TaskRegistry
from app.studies.schemas import StudyRestore
from app.studies.service import ensure_study_access, get_study_restore


class RunRuntime:
    def __init__(
        self,
        *,
        session_factory: async_sessionmaker[AsyncSession],
        settings: Settings,
        executor: RunExecutor | None = None,
        event_bus: InMemoryStudyEventBus | None = None,
        live_chat: LiveChatHub | None = None,
    ) -> None:
        self.session_factory = session_factory
        self.event_bus = event_bus or InMemoryStudyEventBus()
        self.live_chat = live_chat or LiveChatHub()
        self.executor = executor or _configured_executor(settings)
        self.lifecycle = RunLifecycle(
            session_factory=session_factory,
            wake_channel=self.event_bus,
            live_chat=self.live_chat,
        )
        self.tasks = TaskRegistry(
            self._execute,
            self.lifecycle.interrupt_runs,
            shutdown_grace_seconds=settings.run_shutdown_grace_seconds,
        )
        self.streamer = StudyEventStreamer(
            session_factory=session_factory,
            event_bus=self.event_bus,
            live_chat=self.live_chat,
            heartbeat_seconds=settings.stream_heartbeat_seconds,
        )

    async def create_study(self, *, user_id: UUID, message: str) -> StudyRestore:
        created = await self.lifecycle.create_study(user_id=user_id, message=message)
        restore = await self.restore(user_id=user_id, study_id=created.study_id)
        self.tasks.start(created.run_id)
        return restore

    async def accept_plan(self, *, user_id: UUID, plan_id: UUID, version: int) -> AdoptionReceipt:
        return await self.lifecycle.accept_plan(user_id=user_id, plan_id=plan_id, version=version)

    async def create_topic_study(
        self,
        *,
        user_id: UUID,
        topic_id: UUID,
        client_request_id: UUID,
    ) -> TopicStudyReceipt:
        return await self.lifecycle.create_topic_study(
            user_id=user_id,
            topic_id=topic_id,
            client_request_id=client_request_id,
        )

    async def start_lesson(
        self,
        *,
        user_id: UUID,
        topic_id: UUID,
        plan_item_id: UUID | None,
        client_request_id: UUID,
    ) -> LessonLaunch:
        launch = await self.lifecycle.start_lesson(
            user_id=user_id,
            topic_id=topic_id,
            plan_item_id=plan_item_id,
            client_request_id=client_request_id,
        )
        self.tasks.start(launch.run_id)
        return launch

    async def send_message(
        self,
        *,
        user_id: UUID,
        study_id: UUID,
        command: SendMessageCommand,
    ) -> MessageReceipt:
        submitted = await self.lifecycle.send_message(
            user_id=user_id,
            study_id=study_id,
            command=command,
        )
        if submitted.cancel_run_id is not None:
            self.tasks.request_cancel(submitted.cancel_run_id)
        if submitted.start_run_id is not None:
            self.tasks.start(submitted.start_run_id)
        return submitted.receipt

    async def cancel_run(self, *, user_id: UUID, run_id: UUID) -> CancelRunReceipt:
        cancelled = await self.lifecycle.cancel_run(user_id=user_id, run_id=run_id)
        if cancelled.signal_run_id is not None:
            self.tasks.request_cancel(cancelled.signal_run_id)
        return cancelled.receipt

    async def submit_interaction(
        self,
        *,
        user_id: UUID,
        study_id: UUID,
        command: SubmitInteractionCommand,
    ) -> InteractionReceipt:
        submitted = await self.lifecycle.submit_interaction(
            user_id=user_id,
            study_id=study_id,
            command=command,
        )
        if submitted.cancel_run_id is not None:
            self.tasks.request_cancel(submitted.cancel_run_id)
        if submitted.start_run_id is not None:
            self.tasks.start(submitted.start_run_id)
        return submitted.receipt

    async def restore(self, *, user_id: UUID, study_id: UUID) -> StudyRestore:
        return await get_study_restore(
            session_factory=self.session_factory,
            live_chat=self.live_chat,
            user_id=user_id,
            study_id=study_id,
        )

    async def undo_memory_event(self, *, user_id: UUID, event_id: int) -> MemoryUndoReceipt:
        return await self.lifecycle.undo_memory_event(user_id=user_id, event_id=event_id)

    async def ensure_study_access(self, *, user_id: UUID, study_id: UUID) -> None:
        await ensure_study_access(
            session_factory=self.session_factory,
            user_id=user_id,
            study_id=study_id,
        )

    async def startup(self) -> None:
        promoted = await startup_sweep(
            session_factory=self.session_factory,
            wake_channel=self.event_bus,
        )
        for run_id in promoted:
            self.tasks.start(run_id)

    async def shutdown(self) -> None:
        await self.tasks.shutdown()

    async def _execute(self, run_id: UUID, control: RunControl) -> None:
        for next_run_id in await self.lifecycle.execute_run(run_id, control, self.executor):
            self.tasks.start(next_run_id)


def assert_single_worker(settings: Settings) -> None:
    if settings.web_concurrency != 1:
        raise RuntimeError("Nebula v2 requires WEB_CONCURRENCY=1 because its task registry is in-process")


def _configured_executor(settings: Settings) -> RunExecutor:
    if settings.fake_model:
        return FakeRunExecutor(delay_seconds=settings.fake_model_delta_delay_seconds)
    return PydanticRunExecutor(settings=settings)
