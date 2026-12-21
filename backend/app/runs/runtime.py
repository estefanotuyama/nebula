from uuid import UUID

import logfire
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings
from app.core.logfire import safe_exception_attributes
from app.core.wake_channel import InMemoryStudyEventBus
from app.illustration.executor import IllustrationExecutor, PydanticIllustrationExecutor
from app.illustration.service import IllustrationJobService
from app.memory.schemas import MemoryUndoReceipt
from app.plans.schemas import AdoptionReceipt, LessonLaunch, TopicStudyReceipt
from app.runs.executor import FakeRunExecutor, PydanticRunExecutor, RunExecutor, fake_model_bindings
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
from app.sources.ingestion import SourceIngestionService
from app.sources.schemas import SoftDeleteReceipt, SourceUploadReceipt
from app.sources.service import remove_source_from_study
from app.sources.storage import AssetStorage
from app.studies.compaction import (
    CompactionService,
    CompactorExecutor,
    FakeCompactorExecutor,
    PydanticCompactorExecutor,
)
from app.studies.schemas import StudyRestore, StudyTitleReceipt
from app.studies.service import ensure_study_access, get_study_restore, rename_study


class RunRuntime:
    def __init__(
        self,
        *,
        session_factory: async_sessionmaker[AsyncSession],
        settings: Settings,
        executor: RunExecutor | None = None,
        illustration_executor: IllustrationExecutor | None = None,
        compactor_executor: CompactorExecutor | None = None,
        event_bus: InMemoryStudyEventBus | None = None,
        live_chat: LiveChatHub | None = None,
    ) -> None:
        self.session_factory = session_factory
        self.event_bus = event_bus or InMemoryStudyEventBus()
        self.live_chat = live_chat or LiveChatHub()
        self.executor = executor or _configured_executor(settings)
        self.storage = AssetStorage(settings.assets_dir)
        self.lifecycle = RunLifecycle(
            session_factory=session_factory,
            wake_channel=self.event_bus,
            live_chat=self.live_chat,
            storage=self.storage,
            source_max_bytes=settings.source_max_bytes,
            grounding_token_budget=settings.source_grounding_token_budget,
        )
        self.illustrations = IllustrationJobService(
            session_factory=session_factory,
            wake_channel=self.event_bus,
            executor=illustration_executor or _configured_illustration_executor(settings),
        )
        self.compaction = CompactionService(
            session_factory=session_factory,
            wake_channel=self.event_bus,
            executor=compactor_executor or _configured_compactor_executor(settings),
            threshold=settings.tutor_context_input_token_threshold,
        )
        self.source_ingestion = SourceIngestionService(
            session_factory=session_factory,
            storage=self.storage,
            wake_channel=self.event_bus,
            max_bytes=settings.source_max_bytes,
            max_pages=settings.source_max_pages,
            timeout_seconds=settings.source_parse_timeout_seconds,
        )
        self.tasks = TaskRegistry(
            self._execute,
            self.lifecycle.interrupt_runs,
            task_kind="run",
            shutdown_grace_seconds=settings.run_shutdown_grace_seconds,
        )
        self.jobs = TaskRegistry(
            self._execute_job,
            self.illustrations.interrupt_jobs,
            task_kind="illustration",
            shutdown_grace_seconds=settings.run_shutdown_grace_seconds,
        )
        self.source_tasks = TaskRegistry(
            self._execute_ingestion,
            self.source_ingestion.interrupt_sources,
            task_kind="source",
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

    async def create_study_with_source(
        self,
        *,
        user_id: UUID,
        message: str | None,
        filename: str,
        content: bytes,
    ) -> StudyRestore:
        created = await self.lifecycle.create_study_with_source(
            user_id=user_id,
            message=message,
            filename=filename,
            content=content,
        )
        restore = await self.restore(user_id=user_id, study_id=created.study_id)
        self.source_tasks.start(created.source_id)
        return restore

    async def attach_source(
        self,
        *,
        user_id: UUID,
        study_id: UUID,
        filename: str,
        content: bytes,
    ) -> SourceUploadReceipt:
        source = await self.lifecycle.attach_source(
            user_id=user_id,
            study_id=study_id,
            filename=filename,
            content=content,
        )
        self.source_tasks.start(source.id)
        return SourceUploadReceipt(
            source_id=source.id,
            study_id=study_id,
            filename=source.filename,
            status="uploaded",
            scope="study",
        )

    async def remove_source(
        self,
        *,
        user_id: UUID,
        study_id: UUID,
        source_id: UUID,
    ) -> SoftDeleteReceipt:
        return await remove_source_from_study(
            session_factory=self.session_factory,
            wake_channel=self.event_bus,
            user_id=user_id,
            study_id=study_id,
            source_id=source_id,
        )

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

    async def rename_study(self, *, user_id: UUID, study_id: UUID, title: str) -> StudyTitleReceipt:
        return await rename_study(
            session_factory=self.session_factory,
            wake_channel=self.event_bus,
            user_id=user_id,
            study_id=study_id,
            title=title,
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
        pending_error: Exception | None = None
        with logfire.span("startup recovery", role="recovery") as span:
            try:
                sweep = await startup_sweep(
                    session_factory=self.session_factory,
                    wake_channel=self.event_bus,
                )
                for run_id in sweep.runs:
                    self.tasks.start(run_id)
                for job_id in sweep.jobs:
                    self.jobs.start(job_id)
                span.set_attribute("outcome", "completed")
                span.set_attribute("recovered_run_count", len(sweep.runs))
                span.set_attribute("recovered_job_count", len(sweep.jobs))
                span.set_attribute("terminal_run_count", sweep.terminal_run_count)
                span.set_attribute("interrupted_job_count", sweep.interrupted_job_count)
                span.set_attribute("failed_source_count", sweep.failed_source_count)
            except Exception as exc:
                span.set_attribute("outcome", "failed")
                span.set_attributes(dict(safe_exception_attributes(exc)))
                pending_error = exc
        if pending_error is not None:
            raise pending_error

    async def shutdown(self) -> None:
        await self.tasks.shutdown()
        await self.jobs.shutdown()
        await self.source_tasks.shutdown()

    async def _execute(self, run_id: UUID, control: RunControl) -> None:
        followups = await self.lifecycle.execute_run(run_id, control, self.executor)
        for next_run_id in followups.run_ids:
            self.tasks.start(next_run_id)
        for job_id in followups.job_ids:
            self.jobs.start(job_id)
        if followups.compact_study_id is not None and followups.compact_run_id is not None:
            try:
                await self.compaction.maybe_compact(
                    followups.compact_study_id,
                    triggering_run_id=followups.compact_run_id,
                )
            except Exception as exc:
                logfire.error(
                    "Study compaction failed",
                    study_id=str(followups.compact_study_id),
                    run_id=str(followups.compact_run_id),
                    role="compactor",
                    **safe_exception_attributes(exc),
                )
        if followups.promoted_run_id is not None:
            self.tasks.start(followups.promoted_run_id)

    async def _execute_job(self, job_id: UUID, control: RunControl) -> None:
        await self.illustrations.run_job(job_id, control)
        run_id = await self.lifecycle.report_settled_job(job_id)
        if run_id is not None:
            self.tasks.start(run_id)

    async def _execute_ingestion(self, source_id: UUID, control: RunControl) -> None:
        promoted_run_id = await self.source_ingestion.run_ingestion(source_id, control)
        if promoted_run_id is not None:
            self.tasks.start(promoted_run_id)
        for run_id in await self.lifecycle.report_settled_source(source_id):
            self.tasks.start(run_id)


def assert_single_worker(settings: Settings) -> None:
    if settings.web_concurrency != 1:
        raise RuntimeError("Nebula v2 requires WEB_CONCURRENCY=1 because its task registry is in-process")


def _configured_executor(settings: Settings) -> RunExecutor:
    if settings.fake_model:
        return FakeRunExecutor(delay_seconds=settings.fake_model_delta_delay_seconds)
    return PydanticRunExecutor(settings=settings)


def _configured_compactor_executor(settings: Settings) -> CompactorExecutor:
    if settings.fake_model:
        return FakeCompactorExecutor()
    return PydanticCompactorExecutor(settings=settings)


def _configured_illustration_executor(settings: Settings) -> IllustrationExecutor:
    if settings.fake_model:
        # FunctionModel bindings need no provider keys, so eager construction is import-safe.
        binding = fake_model_bindings(settings.fake_model_delta_delay_seconds).illustrator
        return PydanticIllustrationExecutor(binding=binding)
    return PydanticIllustrationExecutor(settings=settings)
