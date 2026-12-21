import asyncio
from datetime import UTC, datetime
from uuid import UUID, uuid4

import pytest
from pytest import MonkeyPatch
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.agents.deps import AgentServices, CancellationToken
from app.canvas.models import CanvasBlock, IllustrationJob
from app.canvas.schemas import AppendOperation, PatchCommand, TextBlock
from app.canvas.service import apply_patch
from app.core.exceptions import ConflictError
from app.core.models import User
from app.core.wake_channel import InMemoryStudyEventBus, StudyWakeChannel
from app.illustration.executor import PydanticIllustrationExecutor
from app.illustration.service import IllustrationJobService
from app.runs import lifecycle as lifecycle_module
from app.runs.executor import (
    FakeRunExecutor,
    RunExecutionContext,
    RunExecutionResult,
    RunPhaseSink,
    TextSink,
    ToolActivitySink,
    fake_model_bindings,
)
from app.runs.lifecycle import RunLifecycle
from app.runs.live_chat import LiveChatHub
from app.runs.models import Run, RunEvent
from app.runs.recovery import startup_sweep
from app.runs.schemas import SendMessageCommand
from app.runs.tasks import RunControl
from app.sources.models import Source
from app.studies.models import Study, StudyMessage


class BlockingFirstWake:
    def __init__(self) -> None:
        self.entered = asyncio.Event()
        self.release = asyncio.Event()
        self.pokes: list[UUID] = []

    async def poke(self, study_id: UUID) -> None:
        self.pokes.append(study_id)
        if len(self.pokes) == 1:
            self.entered.set()
            await self.release.wait()


class TextOnlyExecutor:
    async def execute(
        self,
        context: RunExecutionContext,
        *,
        services: AgentServices,
        event_emitter: StudyWakeChannel,
        cancellation: CancellationToken,
        text_sink: TextSink,
        tool_activity_sink: ToolActivitySink,
        phase_sink: RunPhaseSink,
    ) -> RunExecutionResult:
        del context, services, event_emitter, cancellation, tool_activity_sink, phase_sink
        await text_sink("Atomic answer")
        return RunExecutionResult(
            assistant_text="Atomic answer",
            model_messages=[],
            usage={},
        )


def session_factory(db_session: AsyncSession) -> async_sessionmaker[AsyncSession]:
    bind = db_session.bind
    assert bind is not None
    return async_sessionmaker(bind, expire_on_commit=False)


async def seed_running_turn(
    session: AsyncSession,
) -> tuple[UUID, UUID, UUID]:
    now = datetime.now(UTC)
    user = User()
    session.add(user)
    await session.flush()
    study = Study(
        user_id=user.id,
        title="Lifecycle",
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
        status="running",
        client_message_id=uuid4(),
        model_messages=[],
        schema_version=1,
        started_at=now,
    )
    session.add(run)
    await session.flush()
    session.add(
        StudyMessage(
            study_id=study.id,
            seq=1,
            run_id=run.id,
            role="user",
            content="Explain transactions",
        )
    )
    session.add(
        RunEvent(
            study_id=study.id,
            event_seq=1,
            run_id=run.id,
            kind="run.started",
            payload={"run_id": str(run.id), "status": "running"},
        )
    )
    user_id = user.id
    study_id = study.id
    run_id = run.id
    await session.commit()
    return user_id, study_id, run_id


async def test_message_during_run_queues_promotes_and_retries_idempotently(
    db_session: AsyncSession,
) -> None:
    user_id, study_id, active_run_id = await seed_running_turn(db_session)
    factory = session_factory(db_session)
    bus = InMemoryStudyEventBus()
    lifecycle = RunLifecycle(session_factory=factory, wake_channel=bus, live_chat=LiveChatHub())
    command = SendMessageCommand(content="Now make it concrete", client_message_id=uuid4())

    first = await lifecycle.send_message(user_id=user_id, study_id=study_id, command=command)
    retry = await lifecycle.send_message(user_id=user_id, study_id=study_id, command=command)

    assert first.receipt == retry.receipt
    assert first.cancel_run_id == active_run_id
    queued_run_id = first.receipt.run_id
    async with factory() as session:
        active = await session.get(Run, active_run_id)
        queued = await session.get(Run, queued_run_id)
        assert active is not None and active.status == "cancel_requested"
        assert queued is not None and queued.status == "queued"
        assert (
            await session.scalar(
                select(func.count())
                .select_from(Run)
                .where(Run.client_message_id == command.client_message_id)
            )
            == 1
        )

    control = RunControl()
    control.cancel_requested.set()
    promoted = await lifecycle.execute_run(
        active_run_id,
        control,
        FakeRunExecutor(delay_seconds=0),
    )

    assert promoted.run_ids == (queued_run_id,)
    async with factory() as session:
        active = await session.get(Run, active_run_id)
        queued = await session.get(Run, queued_run_id)
        events = tuple(
            (
                await session.scalars(
                    select(RunEvent).where(RunEvent.study_id == study_id).order_by(RunEvent.event_seq)
                )
            ).all()
        )
        assert active is not None and active.status == "cancelled"
        assert queued is not None and queued.status == "running"
        assert [event.event_seq for event in events] == list(range(1, len(events) + 1))
        assert [event.kind for event in events[-2:]] == ["run.completed", "run.started"]


async def test_fake_model_agents_commit_starter_patches_and_terminal_state(
    db_session: AsyncSession,
) -> None:
    user = User()
    db_session.add(user)
    await db_session.commit()
    user_id = user.id
    factory = session_factory(db_session)
    lifecycle = RunLifecycle(
        session_factory=factory,
        wake_channel=InMemoryStudyEventBus(),
        live_chat=LiveChatHub(),
    )
    created = await lifecycle.create_study(user_id=user_id, message="Teach me locks")

    promoted = await lifecycle.execute_run(
        created.run_id,
        RunControl(),
        FakeRunExecutor(delay_seconds=0),
    )

    assert promoted.run_ids == ()
    async with factory() as session:
        run = await session.get(Run, created.run_id)
        blocks = tuple(
            (
                await session.scalars(
                    select(CanvasBlock)
                    .where(CanvasBlock.study_id == created.study_id)
                    .order_by(CanvasBlock.position)
                )
            ).all()
        )
        messages = tuple(
            (
                await session.scalars(
                    select(StudyMessage)
                    .where(StudyMessage.study_id == created.study_id)
                    .order_by(StudyMessage.seq)
                )
            ).all()
        )
        events = tuple(
            (
                await session.scalars(
                    select(RunEvent).where(RunEvent.study_id == created.study_id).order_by(RunEvent.event_seq)
                )
            ).all()
        )
        assert run is not None and run.status == "completed"
        assert [block.type for block in blocks] == [
            "heading",
            "text",
            "callout",
            "heading",
            "code",
            "key_points",
        ]
        assert [message.role for message in messages] == ["user", "assistant"]
        assert [event.kind for event in events] == [
            "chat.message",
            "run.started",
            "tool.activity",
            "canvas.patch",
            "study.updated",
            "canvas.patch",
            "chat.message",
            "run.completed",
        ]
        assert events[2].payload == {
            "run_id": str(created.run_id),
            "tool_name": "compose_canvas",
        }
        assert [event.event_seq for event in events] == [1, 2, 3, 4, 5, 6, 7, 8]


async def test_cancellation_lock_allows_pre_cancel_patch_and_rejects_post_cancel_patch(
    db_session: AsyncSession,
) -> None:
    user_id, study_id, run_id = await seed_running_turn(db_session)
    factory = session_factory(db_session)
    wake = BlockingFirstWake()
    lifecycle = RunLifecycle(session_factory=factory, wake_channel=wake, live_chat=LiveChatHub())
    first_command = PatchCommand(
        command_id=uuid4(),
        study_id=study_id,
        run_id=run_id,
        origin="composer",
        expected_canvas_version=0,
        operations=(AppendOperation(blocks=(TextBlock(content="Already locked"),)),),
    )

    async def commit_patch() -> object:
        async with factory() as session:
            return await apply_patch(first_command, session=session, wake_channel=wake)

    patch_task = asyncio.create_task(commit_patch())
    await wake.entered.wait()
    cancelled = await lifecycle.cancel_run(user_id=user_id, run_id=run_id)
    wake.release.set()
    await patch_task

    assert cancelled.receipt.status == "cancel_requested"
    async with factory() as session:
        assert await session.scalar(select(func.count()).select_from(CanvasBlock)) == 1

    late_command = PatchCommand(
        command_id=uuid4(),
        study_id=study_id,
        run_id=run_id,
        origin="composer",
        expected_canvas_version=1,
        operations=(AppendOperation(blocks=(TextBlock(content="Too late"),)),),
    )
    with pytest.raises(ConflictError, match="cancellation"):
        async with factory() as session:
            await apply_patch(late_command, session=session, wake_channel=wake)

    control = RunControl()
    control.cancel_requested.set()
    await lifecycle.execute_run(run_id, control, FakeRunExecutor(delay_seconds=0))
    async with factory() as session:
        run = await session.get(Run, run_id)
        assert run is not None and run.status == "cancelled"
        terminal = await session.scalar(
            select(RunEvent).where(RunEvent.run_id == run_id, RunEvent.kind == "run.completed")
        )
        assert terminal is not None and terminal.payload["status"] == "cancelled"


async def test_startup_sweep_fails_interrupted_work_and_promotes_queue(
    db_session: AsyncSession,
) -> None:
    user_id, study_id, running_id = await seed_running_turn(db_session)
    factory = session_factory(db_session)
    async with factory() as session, session.begin():
        queued = Run(
            study_id=study_id,
            run_seq=2,
            trigger="message",
            status="queued",
            model_messages=[],
            schema_version=1,
        )
        session.add(queued)
        await session.flush()
        queued_id = queued.id
        session.add(
            StudyMessage(
                study_id=study_id,
                seq=2,
                run_id=queued_id,
                role="user",
                content="Queued",
            )
        )
        block = CanvasBlock(
            study_id=study_id,
            position=0,
            type="text",
            revision=1,
            status="active",
            semantic_label="Revised",
            payload={"content": "Revised"},
        )
        session.add(block)
        await session.flush()
        # The placeholder was revised away, so the job is stale and must interrupt, never re-dispatch.
        job = IllustrationJob(
            study_id=study_id,
            block_id=block.id,
            expected_block_revision=1,
            status="running",
            request={},
            attempts=1,
        )
        source = Source(
            user_id=user_id,
            study_id=study_id,
            filename="deck.pdf",
            storage_key="deck.pdf",
            mime="application/pdf",
            bytes=1,
            content_hash="hash",
            status="parsing",
        )
        session.add(job)
        await session.flush()
        session.add(source)
        await session.flush()
        job_id = job.id
        source_id = source.id

    bus = InMemoryStudyEventBus()
    sweep = await startup_sweep(session_factory=factory, wake_channel=bus)

    assert sweep.runs == (queued_id,)
    assert sweep.jobs == ()
    async with factory() as session:
        running = await session.get(Run, running_id)
        queued = await session.get(Run, queued_id)
        job = await session.get(IllustrationJob, job_id)
        source = await session.get(Source, source_id)
        events = tuple(
            (
                await session.scalars(
                    select(RunEvent).where(RunEvent.study_id == study_id).order_by(RunEvent.event_seq)
                )
            ).all()
        )
        assert running is not None and running.status == "failed"
        assert running.error_code == "interrupted"
        assert queued is not None and queued.status == "running"
        assert job is not None and job.status == "interrupted"
        assert source is not None and source.status == "failed"
        assert [event.kind for event in events[1:]] == [
            "run.failed",
            "run.started",
            "source.status",
        ]


def _illustration_service(
    factory: async_sessionmaker[AsyncSession],
    bus: InMemoryStudyEventBus,
) -> IllustrationJobService:
    return IllustrationJobService(
        session_factory=factory,
        wake_channel=bus,
        executor=PydanticIllustrationExecutor(binding=fake_model_bindings(0.0).illustrator),
    )


async def _drive_illustration_study(
    db_session: AsyncSession,
    message: str,
) -> tuple[async_sessionmaker[AsyncSession], UUID, CanvasBlock]:
    user = User()
    db_session.add(user)
    await db_session.commit()
    factory = session_factory(db_session)
    bus = InMemoryStudyEventBus()
    lifecycle = RunLifecycle(session_factory=factory, wake_channel=bus, live_chat=LiveChatHub())
    created = await lifecycle.create_study(user_id=user.id, message=message)

    followups = await lifecycle.execute_run(created.run_id, RunControl(), FakeRunExecutor(delay_seconds=0))
    assert len(followups.job_ids) == 1
    job_id = followups.job_ids[0]

    async with factory() as session:
        placeholder = (
            await session.scalars(
                select(CanvasBlock).where(
                    CanvasBlock.study_id == created.study_id, CanvasBlock.type == "illustration"
                )
            )
        ).one()
        assert placeholder.status == "pending"

    await _illustration_service(factory, bus).run_job(job_id, RunControl())

    async with factory() as session:
        block = (
            await session.scalars(
                select(CanvasBlock)
                .where(CanvasBlock.study_id == created.study_id)
                .order_by(CanvasBlock.position.desc())
            )
        ).first()
    assert block is not None
    return factory, created.study_id, block


async def test_autonomous_fake_run_swaps_a_sanitized_illustration(db_session: AsyncSession) -> None:
    _, _, block = await _drive_illustration_study(db_session, "Illustrate how gradient descent works")

    assert block.type == "illustration" and block.status == "active"
    svg = block.payload.get("svg")
    assert isinstance(svg, str) and svg.startswith("<svg") and "ill-" in svg


async def test_autonomous_fake_run_degrades_when_the_drawing_keeps_failing(
    db_session: AsyncSession,
) -> None:
    _, _, block = await _drive_illustration_study(db_session, "Illustrate the broken gradient descent")

    assert block.status == "degraded"
    assert block.degraded_from == "illustration"
    assert block.type != "illustration"


async def test_terminal_transaction_is_atomic_on_payload_failure(
    db_session: AsyncSession,
    monkeypatch: MonkeyPatch,
) -> None:
    _, study_id, run_id = await seed_running_turn(db_session)
    factory = session_factory(db_session)
    lifecycle = RunLifecycle(
        session_factory=factory,
        wake_channel=InMemoryStudyEventBus(),
        live_chat=LiveChatHub(),
    )

    def fail_message_payload(_: StudyMessage) -> dict[str, object]:
        raise RuntimeError("injected terminal failure")

    monkeypatch.setattr(lifecycle_module, "message_payload", fail_message_payload)
    await lifecycle.execute_run(run_id, RunControl(), TextOnlyExecutor())

    async with factory() as session:
        run = await session.get(Run, run_id)
        assistant_count = await session.scalar(
            select(func.count())
            .select_from(StudyMessage)
            .where(StudyMessage.study_id == study_id, StudyMessage.role == "assistant")
        )
        terminal_kinds = tuple(
            (
                await session.scalars(
                    select(RunEvent.kind).where(
                        RunEvent.study_id == study_id,
                        RunEvent.kind.in_(("chat.message", "run.completed", "run.failed")),
                    )
                )
            ).all()
        )
        assert run is not None and run.status == "failed"
        assert assistant_count == 0
        assert terminal_kinds == ("run.failed",)
