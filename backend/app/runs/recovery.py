from collections import defaultdict
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, cast
from uuid import UUID, uuid4

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.canvas.models import CanvasBlock, IllustrationJob
from app.canvas.service import fail_stranded_drafting_plans
from app.core.wake_channel import StudyWakeChannel
from app.plans.models import Plan
from app.runs.models import InteractionEvent, Run, RunEvent
from app.sources.models import Source
from app.sources.service import source_status_payload
from app.studies.models import Study


@dataclass(frozen=True)
class SweepResult:
    runs: tuple[UUID, ...] = ()
    jobs: tuple[UUID, ...] = ()
    terminal_run_count: int = 0
    interrupted_job_count: int = 0
    failed_source_count: int = 0


async def startup_sweep(
    *,
    session_factory: async_sessionmaker[AsyncSession],
    wake_channel: StudyWakeChannel,
) -> SweepResult:
    now = datetime.now(UTC)
    changed_studies: set[UUID] = set()
    promoted: list[UUID] = []
    promoted_jobs: list[UUID] = []

    async with session_factory() as session, session.begin():
        runs = tuple(
            (
                await session.scalars(
                    select(Run)
                    .where(Run.status.in_(("running", "cancel_requested", "queued")))
                    .order_by(Run.study_id, Run.run_seq)
                )
            ).all()
        )
        jobs = tuple(
            (
                await session.scalars(
                    select(IllustrationJob).where(IllustrationJob.status.in_(("queued", "running")))
                )
            ).all()
        )
        sources = tuple(
            (
                await session.scalars(
                    select(Source).where(Source.status == "parsing", Source.deleted_at.is_(None))
                )
            ).all()
        )
        source_topic_ids = {source.topic_id for source in sources if source.topic_id is not None}
        topic_origins = {
            topic_id: origin_study_id
            for topic_id, origin_study_id in (
                await session.execute(
                    select(Plan.topic_id, Plan.origin_study_id).where(
                        Plan.topic_id.in_(source_topic_ids),
                        Plan.status == "accepted",
                    )
                )
            ).all()
            if topic_id is not None
        }
        urgent_study_ids = set(
            (
                await session.scalars(
                    select(InteractionEvent.study_id).where(
                        InteractionEvent.delivery == "immediate",
                        InteractionEvent.consumed_at.is_(None),
                    )
                )
            ).all()
        )
        study_ids = {
            *(run.study_id for run in runs),
            *(job.study_id for job in jobs),
            *(
                source.study_id or topic_origins.get(source.topic_id)
                for source in sources
                if source.study_id is not None or source.topic_id in topic_origins
            ),
            *urgent_study_ids,
        }
        if not study_ids:
            for source in sources:
                source.status = "failed"
                source.error_code = "interrupted"
            return SweepResult(failed_source_count=len(sources))

        locked_studies = tuple(
            (
                await session.scalars(
                    select(Study).where(Study.id.in_(study_ids)).order_by(Study.id).with_for_update()
                )
            ).all()
        )
        locked_ids = {study.id for study in locked_studies}
        counters = {study_id: 0 for study_id in locked_ids}
        sequence_rows = (
            await session.execute(
                select(RunEvent.study_id, func.max(RunEvent.event_seq))
                .where(RunEvent.study_id.in_(locked_ids))
                .group_by(RunEvent.study_id)
            )
        ).all()
        counters.update({study_id: cast(int, event_seq) for study_id, event_seq in sequence_rows})
        run_sequence_rows = (
            await session.execute(
                select(Run.study_id, func.max(Run.run_seq))
                .where(Run.study_id.in_(locked_ids))
                .group_by(Run.study_id)
            )
        ).all()
        run_sequences = {study_id: cast(int, run_seq) for study_id, run_seq in run_sequence_rows}

        def add_event(study_id: UUID, run_id: UUID | None, kind: str, payload: dict[str, Any]) -> None:
            counters[study_id] += 1
            session.add(
                RunEvent(
                    study_id=study_id,
                    event_seq=counters[study_id],
                    run_id=run_id,
                    kind=kind,
                    payload=payload,
                    created_at=now,
                )
            )
            changed_studies.add(study_id)

        runs_by_study: dict[UUID, list[Run]] = defaultdict(list)
        interrupted_run_ids: set[UUID] = set()
        for run in runs:
            runs_by_study[run.study_id].append(run)
            if run.status == "running":
                run.status = "failed"
                run.error_code = "interrupted"
                run.error_detail = "The run was interrupted by a process restart."
                run.completed_at = now
                interrupted_run_ids.add(run.id)
                add_event(
                    run.study_id,
                    run.id,
                    "run.failed",
                    _run_payload(run, status="failed"),
                )
            elif run.status == "cancel_requested":
                run.status = "cancelled"
                run.completed_at = now
                interrupted_run_ids.add(run.id)
                add_event(
                    run.study_id,
                    run.id,
                    "run.completed",
                    _run_payload(run, status="cancelled"),
                )

        await session.flush()
        if interrupted_run_ids:
            claimed_events = tuple(
                (
                    await session.scalars(
                        select(InteractionEvent)
                        .where(
                            InteractionEvent.claimed_by_run_id.in_(interrupted_run_ids),
                            InteractionEvent.consumed_at.is_(None),
                        )
                        .with_for_update()
                    )
                ).all()
            )
            for event in claimed_events:
                event.claimed_by_run_id = None
                event.claimed_at = None
            await fail_stranded_drafting_plans(
                session,
                run_ids=interrupted_run_ids,
                event_counters=counters,
            )
        for study_id, study_runs in runs_by_study.items():
            queued = min(
                (run for run in study_runs if run.status == "queued"),
                key=lambda run: (run.trigger != "interaction", run.run_seq),
                default=None,
            )
            if queued is None:
                continue
            queued.status = "running"
            queued.started_at = now
            promoted.append(queued.id)
            add_event(study_id, queued.id, "run.started", _run_payload(queued, status="running"))

        await session.flush()
        unclaimed_urgent_studies = set(
            (
                await session.scalars(
                    select(InteractionEvent.study_id).where(
                        InteractionEvent.delivery == "immediate",
                        InteractionEvent.consumed_at.is_(None),
                        InteractionEvent.claimed_by_run_id.is_(None),
                    )
                )
            ).all()
        )
        for study_id in sorted(unclaimed_urgent_studies, key=str):
            study_runs = runs_by_study[study_id]
            if any(run.status in {"running", "cancel_requested", "queued"} for run in study_runs):
                continue
            run_seq = run_sequences.get(study_id, 0) + 1
            run_sequences[study_id] = run_seq
            run = Run(
                id=uuid4(),
                study_id=study_id,
                run_seq=run_seq,
                trigger="interaction",
                status="running",
                model_messages=[],
                schema_version=1,
                started_at=now,
                created_at=now,
                updated_at=now,
            )
            session.add(run)
            await session.flush()
            study_runs.append(run)
            promoted.append(run.id)
            add_event(study_id, run.id, "run.started", _run_payload(run, status="running"))

        if jobs:
            job_blocks = {
                block.id: block
                for block in (
                    await session.scalars(
                        select(CanvasBlock).where(CanvasBlock.id.in_({job.block_id for job in jobs}))
                    )
                ).all()
            }
            for job in jobs:
                block = job_blocks.get(job.block_id)
                still_pending = (
                    block is not None
                    and block.type == "illustration"
                    and block.status == "pending"
                    and block.revision == job.expected_block_revision
                )
                if still_pending:
                    # A pending placeholder is re-dispatched idempotently rather than left stuck.
                    job.status = "queued"
                    job.started_at = None
                    promoted_jobs.append(job.id)
                else:
                    job.status = "interrupted"
                    job.completed_at = now

        for source in sources:
            source.status = "failed"
            source.error_code = "interrupted"
            source_study_id = source.study_id or topic_origins.get(source.topic_id)
            if source_study_id is not None:
                add_event(
                    source_study_id,
                    None,
                    "source.status",
                    source_status_payload(source),
                )

    for study_id in changed_studies:
        await wake_channel.poke(study_id)
    return SweepResult(
        runs=tuple(promoted),
        jobs=tuple(promoted_jobs),
        terminal_run_count=len(interrupted_run_ids),
        interrupted_job_count=len(jobs) - len(promoted_jobs),
        failed_source_count=len(sources),
    )


def _run_payload(run: Run, *, status: str) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "run_id": str(run.id),
        "run_seq": run.run_seq,
        "trigger": run.trigger,
        "status": status,
    }
    if status == "failed":
        payload["error"] = {
            "code": "interrupted",
            "message": run.error_detail,
            "retryable": True,
        }
    return payload
