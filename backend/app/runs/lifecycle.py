import asyncio
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Literal, cast
from uuid import UUID, uuid4

import logfire
from sqlalchemy import case, func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.agents.deps import AgentServices, CancellationToken
from app.agents.tutor.prompts import TUTOR_SYSTEM_PROMPT
from app.canvas.models import IllustrationJob
from app.canvas.schemas import (
    IllustrationBlock,
    PatchCommand,
    PatchResult,
    QueueIllustrationResult,
    SourceRef,
)
from app.canvas.service import (
    CanvasInspectorService,
    apply_patch,
    fail_stranded_drafting_plans,
    queue_illustration,
)
from app.core.exceptions import CancellationRequestedError, ConflictError
from app.core.logfire import safe_exception_attributes
from app.core.wake_channel import StudyWakeChannel
from app.memory.schemas import MemoryUndoReceipt
from app.memory.service import MemoryService
from app.plans.service import CoverageService, PlanService
from app.runs.commands import (
    CancelledRun,
    CreatedStudy,
    RunCommands,
    SubmittedInteraction,
    SubmittedTurn,
)
from app.runs.events import ToolActivityPayload
from app.runs.executor import (
    RunExecutionContext,
    RunExecutionResult,
    RunExecutor,
    RunShutdownRequestedError,
)
from app.runs.interactions import (
    claim_unconsumed_interactions,
    consume_claimed_interactions,
    release_claimed_interactions,
)
from app.runs.live_chat import LiveChatHub
from app.runs.models import InteractionEvent, Run, RunEvent
from app.runs.schemas import SendMessageCommand, SubmitInteractionCommand
from app.runs.settled_work import start_settled_work_run
from app.runs.support import (
    acquired_study_title,
    message_payload,
    next_event_seq,
    next_message_seq,
    run_started_payload,
    run_terminal_payload,
)
from app.runs.tasks import RunControl
from app.sources.models import Source
from app.sources.service import SourceService, prepare_source
from app.sources.storage import AssetStorage
from app.studies.models import Study, StudyMessage
from app.studies.projection import bound_stale_tool_results, build_study_projection

TerminalMode = Literal["completed", "failed", "cancelled", "interrupted"]


@dataclass(frozen=True)
class RunFollowups:
    run_ids: tuple[UUID, ...] = ()
    job_ids: tuple[UUID, ...] = ()
    promoted_run_id: UUID | None = None
    compact_study_id: UUID | None = None
    compact_run_id: UUID | None = None


class LifecycleCanvasPatchService:
    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self._session_factory = session_factory

    async def apply_patch(
        self,
        command: PatchCommand,
        *,
        event_emitter: StudyWakeChannel,
    ) -> PatchResult:
        async with self._session_factory() as session:
            return await apply_patch(
                command,
                session=session,
                wake_channel=event_emitter,
            )


class LifecycleIllustrationService:
    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self._session_factory = session_factory

    async def queue_illustration(
        self,
        *,
        command_id: UUID,
        study_id: UUID,
        run_id: UUID | None,
        expected_canvas_version: int,
        placeholder: IllustrationBlock,
        fallback_source_refs: tuple[SourceRef, ...],
        request: dict[str, object],
        target_block_id: UUID | None,
        expected_block_revision: int | None,
        citable_pages: tuple[SourceRef, ...] | None,
        event_emitter: StudyWakeChannel,
    ) -> QueueIllustrationResult:
        async with self._session_factory() as session:
            return await queue_illustration(
                command_id=command_id,
                study_id=study_id,
                run_id=run_id,
                expected_canvas_version=expected_canvas_version,
                placeholder=placeholder,
                fallback_source_refs=fallback_source_refs,
                request=request,
                target_block_id=target_block_id,
                expected_block_revision=expected_block_revision,
                citable_pages=citable_pages,
                session=session,
                wake_channel=event_emitter,
            )


class RunLifecycle:
    def __init__(
        self,
        *,
        session_factory: async_sessionmaker[AsyncSession],
        wake_channel: StudyWakeChannel,
        live_chat: LiveChatHub,
        storage: AssetStorage | None = None,
        source_max_bytes: int = 50 * 1024 * 1024,
        grounding_token_budget: int = 12_000,
    ) -> None:
        storage = storage or AssetStorage("var/assets")
        self._session_factory = session_factory
        self._wake_channel = wake_channel
        self._live_chat = live_chat
        self._storage = storage
        self._source_max_bytes = source_max_bytes
        self._memory = MemoryService(session_factory=session_factory, wake_channel=wake_channel)
        self._agent_services = AgentServices(
            canvas=LifecycleCanvasPatchService(session_factory),
            canvas_inspector=CanvasInspectorService(session_factory),
            illustrations=LifecycleIllustrationService(session_factory),
            memory=self._memory,
            coverage=CoverageService(session_factory=session_factory, wake_channel=wake_channel),
            plans=PlanService(session_factory=session_factory, wake_channel=wake_channel),
            sources=SourceService(
                session_factory=session_factory,
                storage=storage,
                grounding_token_budget=grounding_token_budget,
            ),
        )
        self._commands = RunCommands(
            session_factory=session_factory,
            wake_channel=wake_channel,
        )

    async def create_study(self, *, user_id: UUID, message: str) -> CreatedStudy:
        return await self._commands.create_study(user_id=user_id, message=message)

    async def create_study_with_source(
        self,
        *,
        user_id: UUID,
        message: str | None,
        filename: str,
        content: bytes,
    ):
        study_id = uuid4()
        source = prepare_source(
            self._storage,
            user_id=user_id,
            study_id=study_id,
            filename=filename,
            content=content,
            max_bytes=self._source_max_bytes,
        )
        return await self._commands.create_study_with_source(
            study_id=study_id,
            user_id=user_id,
            message=message,
            source=source,
        )

    async def attach_source(
        self,
        *,
        user_id: UUID,
        study_id: UUID,
        filename: str,
        content: bytes,
    ) -> Source:
        source = prepare_source(
            self._storage,
            user_id=user_id,
            study_id=study_id,
            filename=filename,
            content=content,
            max_bytes=self._source_max_bytes,
        )
        await self._commands.attach_source(user_id=user_id, study_id=study_id, source=source)
        return source

    async def accept_plan(self, *, user_id: UUID, plan_id: UUID, version: int):
        return await self._agent_services.plans.accept_plan(
            user_id=user_id,
            plan_id=plan_id,
            version=version,
        )

    async def create_topic_study(
        self,
        *,
        user_id: UUID,
        topic_id: UUID,
        client_request_id: UUID,
    ):
        return await self._agent_services.plans.create_topic_study(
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
    ):
        return await self._agent_services.plans.start_lesson(
            user_id=user_id,
            topic_id=topic_id,
            plan_item_id=plan_item_id,
            client_request_id=client_request_id,
        )

    async def send_message(
        self,
        *,
        user_id: UUID,
        study_id: UUID,
        command: SendMessageCommand,
    ) -> SubmittedTurn:
        return await self._commands.send_message(
            user_id=user_id,
            study_id=study_id,
            command=command,
        )

    async def cancel_run(self, *, user_id: UUID, run_id: UUID) -> CancelledRun:
        return await self._commands.cancel_run(user_id=user_id, run_id=run_id)

    async def submit_interaction(
        self,
        *,
        user_id: UUID,
        study_id: UUID,
        command: SubmitInteractionCommand,
    ) -> SubmittedInteraction:
        return await self._commands.submit_interaction(
            user_id=user_id,
            study_id=study_id,
            command=command,
        )

    async def undo_memory_event(self, *, user_id: UUID, event_id: int) -> MemoryUndoReceipt:
        return await self._memory.undo_event(user_id=user_id, event_id=event_id)

    async def report_settled_job(self, job_id: UUID) -> UUID | None:
        async with self._session_factory() as session:
            study_id = await session.scalar(
                select(IllustrationJob.study_id).where(IllustrationJob.id == job_id)
            )
        return None if study_id is None else await self._report_settled_work(study_id)

    async def report_settled_source(self, source_id: UUID) -> tuple[UUID, ...]:
        async with self._session_factory() as session:
            study_ids = (
                await session.scalars(
                    select(StudyMessage.study_id)
                    .where(StudyMessage.source_ids.contains([source_id]))
                    .distinct()
                )
            ).all()
        started = [await self._report_settled_work(study_id) for study_id in study_ids]
        return tuple(run_id for run_id in started if run_id is not None)

    async def _report_settled_work(self, study_id: UUID) -> UUID | None:
        async with self._session_factory() as session, session.begin():
            study = await session.scalar(
                select(Study).where(Study.id == study_id, Study.deleted_at.is_(None)).with_for_update()
            )
            if study is None:
                return None
            run_id = await start_settled_work_run(session, study_id=study_id)
        if run_id is not None:
            await self._wake_channel.poke(study_id)
        return run_id

    async def execute_run(
        self,
        run_id: UUID,
        control: RunControl,
        executor: RunExecutor,
    ) -> RunFollowups:
        cancelled: asyncio.CancelledError | None = None
        with logfire.span("run execution", run_id=str(run_id), role="tutor") as span:
            context = await self._execution_context(run_id)
            if context is None:
                span.set_attribute("outcome", "not_started")
                return RunFollowups()

            span.set_attribute("study_id", str(context.study_id))
            await self._live_chat.start(context.study_id, run_id)
            try:
                if control.shutdown_requested.is_set():
                    promoted = await self._finish_run(run_id, mode="interrupted", assistant_text="")
                    span.set_attribute("outcome", "interrupted")
                    return RunFollowups(run_ids=_started_runs(promoted))
                if control.cancel_requested.is_set():
                    promoted = await self._finish_run(run_id, mode="cancelled", assistant_text="")
                    span.set_attribute("outcome", "cancelled")
                    return RunFollowups(run_ids=_started_runs(promoted))
                result = await executor.execute(
                    context,
                    services=self._agent_services,
                    event_emitter=self._wake_channel,
                    cancellation=CancellationToken(
                        cancel_requested=control.cancel_requested,
                        shutdown_requested=control.shutdown_requested,
                    ),
                    text_sink=lambda text: self._live_chat.append(run_id, text),
                    tool_activity_sink=lambda tool_name: self._append_tool_activity(run_id, tool_name),
                    phase_sink=lambda phase: self._live_chat.set_phase(run_id, phase),
                )
                promoted = await self._finish_run(
                    run_id,
                    mode="completed",
                    assistant_text=result.assistant_text,
                    execution_result=result,
                )
                span.set_attribute("outcome", "completed")
                return RunFollowups(
                    run_ids=result.start_run_ids,
                    job_ids=result.launched_job_ids,
                    promoted_run_id=promoted,
                    compact_study_id=context.study_id,
                    compact_run_id=run_id,
                )
            except asyncio.CancelledError as exc:
                span.set_attribute("outcome", "cancelled_by_runtime")
                cancelled = exc
            except RunShutdownRequestedError:
                promoted = await self._finish_run(run_id, mode="interrupted", assistant_text="")
                span.set_attribute("outcome", "interrupted")
                return RunFollowups(run_ids=_started_runs(promoted))
            except CancellationRequestedError:
                promoted = await self._finish_run(run_id, mode="cancelled", assistant_text="")
                span.set_attribute("outcome", "cancelled")
                return RunFollowups(run_ids=_started_runs(promoted))
            except ConflictError as exc:
                promoted = await self._finish_run(
                    run_id, mode="failed", assistant_text="", error_detail=exc.message
                )
                span.set_attribute("outcome", "failed")
                span.set_attribute("error_type", exc.code)
                return RunFollowups(run_ids=_started_runs(promoted))
            except Exception as exc:
                error_attributes = safe_exception_attributes(exc)
                logfire.error(
                    "Run execution failed",
                    run_id=str(run_id),
                    study_id=str(context.study_id),
                    **error_attributes,
                )
                promoted = await self._finish_run(
                    run_id,
                    mode="failed",
                    assistant_text="",
                    error_detail="The run could not be completed.",
                )
                span.set_attribute("outcome", "failed")
                span.set_attributes(dict(error_attributes))
                return RunFollowups(run_ids=_started_runs(promoted))
            finally:
                await self._live_chat.finish(run_id)
        assert cancelled is not None
        raise cancelled

    async def _append_tool_activity(self, run_id: UUID, tool_name: str) -> None:
        study_id: UUID | None = None
        async with self._session_factory() as session, session.begin():
            run = await session.get(Run, run_id)
            if run is None or run.status not in {"running", "cancel_requested"}:
                return
            study = await session.scalar(select(Study).where(Study.id == run.study_id).with_for_update())
            if study is None:
                return
            study_id = study.id
            payload = ToolActivityPayload(run_id=run.id, tool_name=tool_name)
            session.add(
                RunEvent(
                    study_id=study.id,
                    event_seq=await next_event_seq(session, study.id),
                    run_id=run.id,
                    kind="tool.activity",
                    payload=payload.model_dump(mode="json"),
                )
            )
        if study_id is not None:
            await self._wake_channel.poke(study_id)

    async def interrupt_runs(self, run_ids: set[UUID]) -> None:
        if not run_ids:
            return
        now = datetime.now(UTC)
        changed_studies: set[UUID] = set()
        async with self._session_factory() as session, session.begin():
            study_ids = set(
                (
                    await session.scalars(
                        select(Run.study_id).where(
                            Run.id.in_(run_ids),
                            Run.status.in_(("running", "cancel_requested")),
                        )
                    )
                ).all()
            )
            if not study_ids:
                return
            await session.scalars(
                select(Study).where(Study.id.in_(study_ids)).order_by(Study.id).with_for_update()
            )
            runs = tuple(
                (
                    await session.scalars(
                        select(Run).where(
                            Run.id.in_(run_ids),
                            Run.status.in_(("running", "cancel_requested")),
                        )
                    )
                ).all()
            )
            claimed_events = tuple(
                (
                    await session.scalars(
                        select(InteractionEvent)
                        .where(
                            InteractionEvent.claimed_by_run_id.in_({run.id for run in runs}),
                            InteractionEvent.consumed_at.is_(None),
                        )
                        .with_for_update()
                    )
                ).all()
            )
            for interaction in claimed_events:
                interaction.claimed_by_run_id = None
                interaction.claimed_at = None
            sequence_rows = (
                await session.execute(
                    select(RunEvent.study_id, func.max(RunEvent.event_seq))
                    .where(RunEvent.study_id.in_(study_ids))
                    .group_by(RunEvent.study_id)
                )
            ).all()
            counters = {study_id: cast(int, event_seq) for study_id, event_seq in sequence_rows}
            for run in runs:
                counters[run.study_id] = counters.get(run.study_id, 0) + 1
                run.status = "failed"
                run.error_code = "interrupted"
                run.error_detail = "The run was interrupted during process shutdown."
                run.completed_at = now
                session.add(
                    RunEvent(
                        study_id=run.study_id,
                        event_seq=counters[run.study_id],
                        run_id=run.id,
                        kind="run.failed",
                        payload=run_terminal_payload(run, status="failed"),
                        created_at=now,
                    )
                )
                changed_studies.add(run.study_id)
            await fail_stranded_drafting_plans(
                session,
                run_ids={run.id for run in runs},
                event_counters=counters,
            )
        for study_id in changed_studies:
            await self._wake_channel.poke(study_id)

    async def _execution_context(self, run_id: UUID) -> RunExecutionContext | None:
        async with self._session_factory() as session, session.begin():
            run = await session.get(Run, run_id)
            if run is None or run.status not in {"running", "cancel_requested"}:
                return None
            study = await session.scalar(select(Study).where(Study.id == run.study_id).with_for_update())
            if study is None:
                return None
            if run.status == "running":
                await claim_unconsumed_interactions(session, run=run)
            projection = await build_study_projection(
                session,
                run_id=run_id,
                system_prompt=TUTOR_SYSTEM_PROMPT,
            )
            if projection is None:
                return None
            return RunExecutionContext(
                run_id=run_id,
                study_id=projection.snapshot.study_id,
                projection=projection,
            )

    async def _finish_run(
        self,
        run_id: UUID,
        *,
        mode: TerminalMode,
        assistant_text: str,
        execution_result: RunExecutionResult | None = None,
        error_detail: str | None = None,
    ) -> UUID | None:
        promoted_run_id: UUID | None = None
        study_id: UUID | None = None
        changed = False
        async with self._session_factory() as session, session.begin():
            run_study_id = await session.scalar(select(Run.study_id).where(Run.id == run_id))
            if run_study_id is None:
                return None
            study = await session.scalar(select(Study).where(Study.id == run_study_id).with_for_update())
            run = await session.get(Run, run_id)
            if run is None:
                return None
            if study is None or run.status in {"completed", "failed", "cancelled"}:
                return None

            study_id = study.id
            now = datetime.now(UTC)
            terminal_mode = (
                "cancelled" if run.status == "cancel_requested" and mode != "interrupted" else mode
            )
            event_seq = await next_event_seq(session, study.id)
            events: list[RunEvent] = []
            if terminal_mode == "completed":
                message = StudyMessage(
                    id=uuid4(),
                    study_id=study.id,
                    seq=await next_message_seq(session, study.id),
                    run_id=run.id,
                    role="assistant",
                    content=assistant_text,
                    created_at=now,
                )
                run.status = "completed"
                if execution_result is None:
                    raise RuntimeError("A completed run requires its model messages and usage")
                run.model_messages = bound_stale_tool_results(execution_result.model_messages)
                run.usage = execution_result.usage
                events.append(
                    RunEvent(
                        study_id=study.id,
                        event_seq=event_seq,
                        run_id=run.id,
                        kind="chat.message",
                        payload=message_payload(message),
                        created_at=now,
                    )
                )
                event_seq += 1
                session.add(message)
            elif terminal_mode == "cancelled":
                run.status = "cancelled"
            else:
                run.status = "failed"
                run.error_code = "interrupted" if terminal_mode == "interrupted" else "run_execution_failed"
                run.error_detail = error_detail or "The run was interrupted before it completed."

            if run.status == "completed":
                await consume_claimed_interactions(session, run_id=run.id)
            else:
                await release_claimed_interactions(session, run_id=run.id)

            event_counters = {study.id: event_seq - 1}
            await fail_stranded_drafting_plans(
                session,
                run_ids={run.id},
                event_counters=event_counters,
            )
            event_seq = event_counters[study.id] + 1

            acquired_title = await acquired_study_title(session, study)
            if acquired_title is not None:
                study.title = acquired_title
                events.append(
                    RunEvent(
                        study_id=study.id,
                        event_seq=event_seq,
                        run_id=run.id,
                        kind="study.updated",
                        payload={"title": acquired_title},
                        created_at=now,
                    )
                )
                event_seq += 1

            run.completed_at = now
            terminal_kind = "run.failed" if run.status == "failed" else "run.completed"
            events.append(
                RunEvent(
                    study_id=study.id,
                    event_seq=event_seq,
                    run_id=run.id,
                    kind=terminal_kind,
                    payload=run_terminal_payload(run, status=run.status),
                    created_at=now,
                )
            )
            event_seq += 1
            queued = None
            if terminal_mode != "interrupted":
                queued = await session.scalar(
                    select(Run)
                    .where(Run.study_id == study.id, Run.status == "queued")
                    .order_by(case((Run.trigger == "interaction", 0), else_=1), Run.run_seq)
                    .with_for_update()
                    .limit(1)
                )
            if queued is not None:
                queued.status = "running"
                queued.started_at = now
                promoted_run_id = queued.id
                events.append(
                    RunEvent(
                        study_id=study.id,
                        event_seq=event_seq,
                        run_id=queued.id,
                        kind="run.started",
                        payload=run_started_payload(queued),
                        created_at=now,
                    )
                )
            study.last_activity_at = now
            session.add_all(events)
            changed = True
            if queued is None and run.status == "completed":
                await session.flush()
                promoted_run_id = await start_settled_work_run(session, study_id=study.id)

        if changed and study_id is not None:
            await self._wake_channel.poke(study_id)
        return promoted_run_id


def _started_runs(run_id: UUID | None) -> tuple[UUID, ...]:
    return () if run_id is None else (run_id,)
