import asyncio
from datetime import UTC, datetime
from uuid import UUID, uuid4

from pytest import MonkeyPatch
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.canvas.models import CanvasBlock
from app.canvas.schemas import AppendOperation, PatchCommand, PlanBlock, PlanBlockItem, TextBlock
from app.canvas.service import apply_patch
from app.core.exceptions import CancellationRequestedError
from app.core.models import User
from app.core.wake_channel import InMemoryStudyEventBus
from app.runs.executor import FakeRunExecutor
from app.runs.lifecycle import RunLifecycle
from app.runs.live_chat import LiveChatHub
from app.runs.models import Run, RunEvent
from app.runs.recovery import startup_sweep
from app.runs.tasks import RunControl
from app.studies.models import Study, StudyMessage


def session_factory(db_session: AsyncSession) -> async_sessionmaker[AsyncSession]:
    bind = db_session.bind
    assert bind is not None
    return async_sessionmaker(bind, expire_on_commit=False)


def _lifecycle(factory: async_sessionmaker[AsyncSession]) -> RunLifecycle:
    return RunLifecycle(
        session_factory=factory,
        wake_channel=InMemoryStudyEventBus(),
        live_chat=LiveChatHub(),
    )


def _drafting_plan() -> PlanBlock:
    return PlanBlock(
        plan_id=uuid4(),
        status="drafting",
        title="Drafting plan",
        items=(
            PlanBlockItem(
                item_key="drafting",
                title="Drafting the learning path",
                objective="Turning the confirmed goal into a prerequisite-aware sequence.",
            ),
        ),
    )


async def _plan_blocks(session: AsyncSession, study_id: UUID) -> tuple[CanvasBlock, ...]:
    return tuple(
        (
            await session.scalars(
                select(CanvasBlock)
                .where(CanvasBlock.study_id == study_id, CanvasBlock.type == "plan")
                .order_by(CanvasBlock.position)
            )
        ).all()
    )


def _assert_failed_drafting_card(block: CanvasBlock) -> None:
    assert block.status == "failed"
    assert block.payload["status"] == "drafting"
    assert block.payload["title"] == "Drafting plan"


def _failed_plan_patch(events: tuple[RunEvent, ...]) -> RunEvent:
    patches = tuple(
        event
        for event in events
        if event.kind == "canvas.patch"
        and any(
            operation.get("op") == "replace" and (operation.get("block") or {}).get("status") == "failed"
            for operation in event.payload.get("operations", ())
        )
    )
    assert len(patches) == 1
    assert patches[0].payload["origin"] == "plan_projection"
    return patches[0]


async def test_cancelling_draft_plan_fails_the_placeholder(
    db_session: AsyncSession,
    monkeypatch: MonkeyPatch,
) -> None:
    user = User()
    db_session.add(user)
    await db_session.commit()
    factory = session_factory(db_session)
    lifecycle = _lifecycle(factory)
    created = await lifecycle.create_study(user_id=user.id, message="I want to master LLMs")
    control = RunControl()
    planner_started = asyncio.Event()

    async def wait_for_cancel(ctx: object, brief: object) -> object:
        del ctx, brief
        planner_started.set()
        await control.cancel_requested.wait()
        raise CancellationRequestedError("run cancellation was requested")

    monkeypatch.setattr("app.agents.tutor.agent._run_planner", wait_for_cancel)
    execution = asyncio.create_task(
        lifecycle.execute_run(created.run_id, control, FakeRunExecutor(delay_seconds=0))
    )
    await asyncio.wait_for(planner_started.wait(), timeout=10)
    await lifecycle.cancel_run(user_id=user.id, run_id=created.run_id)
    control.cancel_requested.set()
    await asyncio.wait_for(execution, timeout=10)

    async with factory() as session:
        run = await session.get(Run, created.run_id)
        blocks = await _plan_blocks(session, created.study_id)
        events = tuple(
            (
                await session.scalars(
                    select(RunEvent).where(RunEvent.study_id == created.study_id).order_by(RunEvent.event_seq)
                )
            ).all()
        )

    assert run is not None and run.status == "cancelled"
    assert len(blocks) == 1
    _assert_failed_drafting_card(blocks[0])
    _failed_plan_patch(events)


async def test_failed_draft_plan_fails_the_placeholder(
    db_session: AsyncSession,
    monkeypatch: MonkeyPatch,
) -> None:
    user = User()
    db_session.add(user)
    await db_session.commit()
    factory = session_factory(db_session)
    lifecycle = _lifecycle(factory)
    created = await lifecycle.create_study(user_id=user.id, message="I want to master LLMs")

    async def explode(ctx: object, brief: object) -> object:
        del ctx, brief
        raise RuntimeError("planner exploded")

    monkeypatch.setattr("app.agents.tutor.agent._run_planner", explode)
    await lifecycle.execute_run(created.run_id, RunControl(), FakeRunExecutor(delay_seconds=0))

    async with factory() as session:
        run = await session.get(Run, created.run_id)
        blocks = await _plan_blocks(session, created.study_id)
        events = tuple(
            (
                await session.scalars(
                    select(RunEvent).where(RunEvent.study_id == created.study_id).order_by(RunEvent.event_seq)
                )
            ).all()
        )

    assert run is not None and run.status == "failed"
    assert len(blocks) == 1
    _assert_failed_drafting_card(blocks[0])
    _failed_plan_patch(events)


async def test_startup_sweep_fails_a_stranded_drafting_plan(db_session: AsyncSession) -> None:
    now = datetime.now(UTC)
    user = User()
    db_session.add(user)
    await db_session.flush()
    study = Study(
        user_id=user.id,
        title="Interrupted draft",
        language="en",
        canvas_version=0,
        last_activity_at=now,
    )
    db_session.add(study)
    await db_session.flush()
    running = Run(
        study_id=study.id,
        run_seq=1,
        trigger="message",
        status="running",
        model_messages=[],
        schema_version=1,
        started_at=now,
    )
    db_session.add(running)
    await db_session.flush()
    db_session.add(
        StudyMessage(
            study_id=study.id,
            seq=1,
            run_id=running.id,
            role="user",
            content="I want to master LLMs",
        )
    )
    db_session.add(
        RunEvent(
            study_id=study.id,
            event_seq=1,
            run_id=running.id,
            kind="run.started",
            payload={"run_id": str(running.id), "status": "running"},
        )
    )
    study_id = study.id
    running_id = running.id
    await db_session.commit()

    factory = session_factory(db_session)
    bus = InMemoryStudyEventBus()
    async with factory() as session:
        await apply_patch(
            PatchCommand(
                command_id=uuid4(),
                study_id=study_id,
                run_id=None,
                origin="composer",
                expected_canvas_version=0,
                operations=(AppendOperation(blocks=(TextBlock(content="Keep me.", style="default"),)),),
            ),
            session=session,
            wake_channel=bus,
        )
        await apply_patch(
            PatchCommand(
                command_id=uuid4(),
                study_id=study_id,
                run_id=None,
                origin="plan_projection",
                expected_canvas_version=1,
                operations=(
                    AppendOperation(
                        blocks=(
                            PlanBlock(
                                plan_id=uuid4(),
                                version=1,
                                status="validated",
                                title="A durable learning path",
                                items=(
                                    PlanBlockItem(
                                        item_key="foundations",
                                        title="Foundations",
                                        objective="Establish the concepts needed for later practice.",
                                    ),
                                ),
                            ),
                        ),
                    ),
                ),
            ),
            session=session,
            wake_channel=bus,
        )
        await apply_patch(
            PatchCommand(
                command_id=uuid4(),
                study_id=study_id,
                run_id=running_id,
                origin="plan_projection",
                expected_canvas_version=2,
                operations=(AppendOperation(blocks=(_drafting_plan(),)),),
            ),
            session=session,
            wake_channel=bus,
        )

    sweep = await startup_sweep(session_factory=factory, wake_channel=bus)
    assert sweep.runs == ()

    async with factory() as session:
        run = await session.get(Run, running_id)
        blocks = tuple(
            (
                await session.scalars(
                    select(CanvasBlock).where(CanvasBlock.study_id == study_id).order_by(CanvasBlock.position)
                )
            ).all()
        )
        events = tuple(
            (
                await session.scalars(
                    select(RunEvent).where(RunEvent.study_id == study_id).order_by(RunEvent.event_seq)
                )
            ).all()
        )

    assert run is not None and run.status == "failed"
    assert [block.type for block in blocks] == ["text", "plan", "plan"]
    assert blocks[0].status == "active"
    assert blocks[1].status == "active" and blocks[1].payload["status"] == "validated"
    _assert_failed_drafting_card(blocks[2])
    _failed_plan_patch(events)
