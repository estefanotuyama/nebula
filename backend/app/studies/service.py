from datetime import UTC, datetime
from typing import Literal, cast
from uuid import UUID

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.canvas.models import CanvasBlock, IllustrationJob
from app.canvas.schemas import redacted_block_payload
from app.core.exceptions import NotFoundError
from app.core.wake_channel import StudyWakeChannel
from app.plans.models import Plan, PlanItemCoverage, PlanVersion
from app.plans.schemas import PlanSnapshot
from app.runs.events import ToolActivityPayload
from app.runs.interactions import learner_interaction_state
from app.runs.live_chat import LiveChatHub
from app.runs.models import InteractionEvent, Run, RunEvent
from app.runs.settled_work import SETTLED_WORK_TRIGGER
from app.runs.support import next_event_seq
from app.sources.models import Source
from app.sources.service import source_scope
from app.studies.models import Study, StudyMessage
from app.studies.schemas import (
    ActionChipView,
    CanvasBlockView,
    InteractionProjection,
    MessageAttachmentView,
    PartialChatView,
    PendingJobView,
    RunErrorView,
    RunToolActivityView,
    RunView,
    SourceStatusView,
    StudyMessageView,
    StudyRestore,
    StudyTitleReceipt,
    ToolActivityStepView,
    TopicStripView,
)
from app.topics.models import Topic


async def ensure_study_access(
    *,
    session_factory: async_sessionmaker[AsyncSession],
    user_id: UUID,
    study_id: UUID,
) -> None:
    async with session_factory() as session:
        exists = await session.scalar(
            select(Study.id).where(
                Study.id == study_id,
                Study.user_id == user_id,
                Study.deleted_at.is_(None),
            )
        )
    if exists is None:
        raise NotFoundError("Study", str(study_id))


async def set_study_deleted(
    *,
    session: AsyncSession,
    user_id: UUID,
    study_id: UUID,
    deleted: bool,
) -> None:
    # Soft deletion changes only the target row; children are never cascaded.
    study = await session.scalar(
        select(Study).where(Study.id == study_id, Study.user_id == user_id).with_for_update()
    )
    if study is None:
        raise NotFoundError("Study", str(study_id))
    study.deleted_at = datetime.now(UTC) if deleted else None


async def rename_study(
    *,
    session_factory: async_sessionmaker[AsyncSession],
    wake_channel: StudyWakeChannel,
    user_id: UUID,
    study_id: UUID,
    title: str,
) -> StudyTitleReceipt:
    """Give a study the name the learner chose, and announce it on the study's stream."""
    async with session_factory() as session, session.begin():
        study = await session.scalar(
            select(Study)
            .where(
                Study.id == study_id,
                Study.user_id == user_id,
                Study.deleted_at.is_(None),
            )
            .with_for_update()
        )
        if study is None:
            raise NotFoundError("Study", str(study_id))
        # A learner's name outranks the model's: acquired_study_title only fires while the title is
        # still the placeholder, so renaming also settles the study's name for good.
        study.title = title
        session.add(
            RunEvent(
                study_id=study.id,
                event_seq=await next_event_seq(session, study.id),
                run_id=None,
                kind="study.updated",
                payload={"title": title},
            )
        )
    await wake_channel.poke(study_id)
    return StudyTitleReceipt(id=study_id, title=title)


async def get_study_restore(
    *,
    session_factory: async_sessionmaker[AsyncSession],
    live_chat: LiveChatHub,
    user_id: UUID,
    study_id: UUID,
) -> StudyRestore:
    async with session_factory() as session:
        await session.connection(execution_options={"isolation_level": "REPEATABLE READ"})
        study = await session.scalar(
            select(Study).where(
                Study.id == study_id,
                Study.user_id == user_id,
                Study.deleted_at.is_(None),
            )
        )
        if study is None:
            raise NotFoundError("Study", str(study_id))

        message_rows = (
            await session.scalars(
                select(StudyMessage).where(StudyMessage.study_id == study_id).order_by(StudyMessage.seq)
            )
        ).all()
        attached_ids = {source_id for row in message_rows for source_id in row.source_ids}
        attached_sources = (
            {
                source.id: source
                for source in (
                    await session.scalars(
                        select(Source).where(Source.id.in_(attached_ids), Source.user_id == user_id)
                    )
                ).all()
            }
            if attached_ids
            else {}
        )
        messages = tuple(_message_view(row, attached_sources) for row in message_rows)
        blocks = tuple(
            _block_view(row)
            for row in (
                await session.scalars(
                    select(CanvasBlock).where(CanvasBlock.study_id == study_id).order_by(CanvasBlock.position)
                )
            ).all()
        )
        interactions = tuple(
            _interaction_view(row, block)
            for row, block in (
                await session.execute(
                    select(InteractionEvent, CanvasBlock)
                    .join(
                        CanvasBlock,
                        (CanvasBlock.id == InteractionEvent.block_id)
                        & (CanvasBlock.revision == InteractionEvent.block_revision),
                    )
                    .where(InteractionEvent.study_id == study_id)
                    .order_by(InteractionEvent.occurred_at, InteractionEvent.event_id)
                )
            ).all()
        )
        run_rows = tuple(
            (
                await session.scalars(
                    select(Run)
                    .where(
                        Run.study_id == study_id,
                        Run.status.in_(("running", "cancel_requested", "queued")),
                    )
                    .order_by(Run.run_seq)
                )
            ).all()
        )
        active_row = next(
            (row for row in run_rows if row.status in {"running", "cancel_requested"}),
            None,
        )
        active_run = _run_view(active_row) if active_row is not None else None
        queued_runs = tuple(_run_view(row) for row in run_rows if row.status == "queued")
        latest_run = await session.scalar(
            select(Run).where(Run.study_id == study_id).order_by(Run.run_seq.desc()).limit(1)
        )
        run_error = (
            RunErrorView(
                run_id=latest_run.id,
                code=latest_run.error_code or "run_execution_failed",
                message=latest_run.error_detail or "The run could not be completed.",
            )
            # The learner did not ask for a background report, so its failure is not theirs to see.
            if latest_run is not None
            and latest_run.status == "failed"
            and latest_run.trigger != SETTLED_WORK_TRIGGER
            else None
        )
        activity_rows = tuple(
            (
                await session.scalars(
                    select(RunEvent)
                    .where(RunEvent.study_id == study_id, RunEvent.kind == "tool.activity")
                    .order_by(RunEvent.event_seq)
                )
            ).all()
        )
        jobs = tuple(
            _job_view(row)
            for row in (
                await session.scalars(
                    select(IllustrationJob)
                    .where(
                        IllustrationJob.study_id == study_id,
                        IllustrationJob.status.in_(("queued", "running")),
                    )
                    .order_by(IllustrationJob.created_at, IllustrationJob.id)
                )
            ).all()
        )
        source_ownership = Source.study_id == study_id
        if study.topic_id is not None:
            source_ownership = or_(source_ownership, Source.topic_id == study.topic_id)
        source_rows = (
            await session.scalars(
                select(Source)
                .where(
                    Source.user_id == user_id,
                    Source.deleted_at.is_(None),
                    source_ownership,
                )
                .order_by(Source.created_at, Source.id)
            )
        ).all()
        topic = await _topic_view(session, study.topic_id, study.plan_item_id)
        action_chips = await _action_chips(session, study)
        stream_cursor = cast(
            int,
            await session.scalar(
                select(func.coalesce(func.max(RunEvent.event_seq), 0)).where(RunEvent.study_id == study_id)
            ),
        )

        partial_chat = None
        if active_row is not None:
            snapshot = live_chat.snapshot(active_row.id)
            partial_chat = PartialChatView(
                run_id=active_row.id,
                text=snapshot.text,
                through_offset=snapshot.through_offset,
                phase=snapshot.phase,
            )

        return StudyRestore(
            id=study.id,
            title=study.title,
            language=study.language,
            canvas_version=study.canvas_version,
            messages=messages,
            blocks=blocks,
            interactions=interactions,
            active_run=active_run,
            queued_runs=queued_runs,
            run_error=run_error,
            partial_chat=partial_chat,
            tool_activity=_tool_activity_views(activity_rows),
            pending_jobs=jobs,
            action_chips=action_chips,
            topic=topic,
            sources=tuple(_source_view(row) for row in source_rows),
            stream_cursor=stream_cursor,
        )


def _message_view(row: StudyMessage, sources: dict[UUID, Source]) -> StudyMessageView:
    return StudyMessageView(
        id=row.id,
        seq=row.seq,
        run_id=row.run_id,
        role=cast(Literal["user", "assistant"], row.role),
        content=row.content,
        pinned_block_id=row.pinned_block_id,
        attachments=tuple(
            MessageAttachmentView(
                id=source_id,
                filename=sources[source_id].filename if source_id in sources else "Source unavailable",
                removed=source_id not in sources or sources[source_id].deleted_at is not None,
            )
            for source_id in row.source_ids
        ),
        created_at=row.created_at,
    )


def _block_view(row: CanvasBlock) -> CanvasBlockView:
    return CanvasBlockView(
        id=row.id,
        position=row.position,
        type=row.type,
        revision=row.revision,
        status=cast(Literal["active", "pending", "degraded", "failed"], row.status),
        semantic_label=row.semantic_label,
        payload=redacted_block_payload(row.type, row.payload),
        source_refs=tuple(row.source_refs or ()),
        degraded_from=row.degraded_from,
    )


def _interaction_view(row: InteractionEvent, block: CanvasBlock) -> InteractionProjection:
    return InteractionProjection(
        event_id=row.event_id,
        block_id=row.block_id,
        block_revision=row.block_revision,
        kind=row.kind,
        state=learner_interaction_state(row, block),
    )


def _tool_activity_views(rows: tuple[RunEvent, ...]) -> tuple[RunToolActivityView, ...]:
    steps_by_run: dict[UUID, list[ToolActivityStepView]] = {}
    for row in rows:
        if row.run_id is None:
            continue
        payload = ToolActivityPayload.model_validate(row.payload)
        if payload.run_id != row.run_id:
            raise RuntimeError("tool activity payload does not match its run")
        steps_by_run.setdefault(row.run_id, []).append(
            ToolActivityStepView(event_seq=row.event_seq, tool_name=payload.tool_name)
        )
    return tuple(
        RunToolActivityView(run_id=run_id, steps=tuple(steps)) for run_id, steps in steps_by_run.items()
    )


def _run_view(row: Run) -> RunView:
    return RunView(
        id=row.id,
        run_seq=row.run_seq,
        trigger=cast(Literal["message", "interaction", "lesson_start", "work_settled"], row.trigger),
        status=cast(Literal["queued", "running", "cancel_requested"], row.status),
        started_at=row.started_at,
    )


def _job_view(row: IllustrationJob) -> PendingJobView:
    return PendingJobView(
        id=row.id,
        block_id=row.block_id,
        expected_block_revision=row.expected_block_revision,
        status=cast(Literal["queued", "running"], row.status),
    )


def _source_view(row: Source) -> SourceStatusView:
    return SourceStatusView(
        id=row.id,
        filename=row.filename,
        status=cast(Literal["uploaded", "parsing", "ready", "failed"], row.status),
        error_code=row.error_code,
        page_count=row.page_count,
        scope=source_scope(row),
    )


async def _topic_view(
    session: AsyncSession,
    topic_id: UUID | None,
    plan_item_id: UUID | None,
) -> TopicStripView | None:
    if topic_id is None:
        return None
    row = await session.get(Topic, topic_id)
    if row is None or row.deleted_at is not None:
        return None
    plan = await session.scalar(select(Plan).where(Plan.topic_id == row.id, Plan.status == "accepted"))
    if plan is None or plan.accepted_version is None:
        return TopicStripView(
            id=row.id,
            name=row.name,
            goal=row.goal,
            current_plan_item_id=None,
            current_item_title=None,
            current_item_covered=False,
            covered_item_count=0,
            plan_item_count=0,
        )
    snapshot_payload = await session.scalar(
        select(PlanVersion.snapshot).where(
            PlanVersion.plan_id == plan.id,
            PlanVersion.version == plan.accepted_version,
        )
    )
    if snapshot_payload is None:
        raise RuntimeError("accepted plan is missing its snapshot")
    snapshot = PlanSnapshot.model_validate(snapshot_payload)
    coverage = {
        item_id: state
        for item_id, state in (
            await session.execute(
                select(PlanItemCoverage.plan_item_id, PlanItemCoverage.state).where(
                    PlanItemCoverage.plan_item_id.in_(tuple(item.plan_item_id for item in snapshot.items))
                )
            )
        ).all()
    }
    current_item = next(
        (item for item in snapshot.items if item.plan_item_id == plan_item_id),
        None,
    )
    return TopicStripView(
        id=row.id,
        name=row.name,
        goal=row.goal,
        current_plan_item_id=plan_item_id,
        current_item_title=current_item.title if current_item is not None else None,
        current_item_covered=plan_item_id is not None and coverage.get(plan_item_id) == "covered",
        covered_item_count=sum(state == "covered" for state in coverage.values()),
        plan_item_count=len(snapshot.items),
    )


async def _action_chips(session: AsyncSession, study: Study) -> tuple[ActionChipView, ...]:
    topic_id = await session.scalar(
        select(Plan.topic_id)
        .where(
            Plan.origin_study_id == study.id,
            Plan.status == "accepted",
            Plan.topic_id.is_not(None),
        )
        .limit(1)
    )
    if topic_id is None:
        return ()
    lesson = await session.scalar(
        select(Study)
        .where(
            Study.topic_id == topic_id,
            Study.id != study.id,
            Study.plan_item_id.is_not(None),
            Study.deleted_at.is_(None),
        )
        .order_by(Study.last_activity_at.desc())
        .limit(1)
    )
    if lesson is None:
        return (
            ActionChipView(
                kind="start_first_lesson",
                label="Start first lesson",
                target_id=topic_id,
            ),
        )
    return (
        ActionChipView(
            kind="open_lesson",
            label=f"Open {lesson.title}",
            target_id=lesson.id,
        ),
    )
