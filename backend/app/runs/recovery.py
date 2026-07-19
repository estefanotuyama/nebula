from collections import defaultdict
from datetime import UTC, datetime
from typing import Any, cast
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.canvas.models import IllustrationJob
from app.core.wake_channel import StudyWakeChannel
from app.runs.models import Run, RunEvent
from app.sources.models import Source
from app.studies.models import Study


async def startup_sweep(
    *,
    session_factory: async_sessionmaker[AsyncSession],
    wake_channel: StudyWakeChannel,
) -> tuple[UUID, ...]:
    now = datetime.now(UTC)
    changed_studies: set[UUID] = set()
    promoted: list[UUID] = []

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
        sources = tuple((await session.scalars(select(Source).where(Source.status == "parsing"))).all())
        study_ids = {
            *(run.study_id for run in runs),
            *(job.study_id for job in jobs),
            *(source.study_id for source in sources if source.study_id is not None),
        }
        if not study_ids:
            for source in sources:
                source.status = "failed"
                source.error_code = "interrupted"
            return ()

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
        for run in runs:
            runs_by_study[run.study_id].append(run)
            if run.status == "running":
                run.status = "failed"
                run.error_code = "interrupted"
                run.error_detail = "The run was interrupted by a process restart."
                run.completed_at = now
                add_event(
                    run.study_id,
                    run.id,
                    "run.failed",
                    _run_payload(run, status="failed"),
                )
            elif run.status == "cancel_requested":
                run.status = "cancelled"
                run.completed_at = now
                add_event(
                    run.study_id,
                    run.id,
                    "run.completed",
                    _run_payload(run, status="cancelled"),
                )

        await session.flush()
        for study_id, study_runs in runs_by_study.items():
            queued = next((run for run in study_runs if run.status == "queued"), None)
            if queued is None:
                continue
            queued.status = "running"
            queued.started_at = now
            promoted.append(queued.id)
            add_event(study_id, queued.id, "run.started", _run_payload(queued, status="running"))

        for job in jobs:
            job.status = "interrupted"
            job.completed_at = now
            add_event(
                job.study_id,
                None,
                "canvas.job",
                {
                    "job_id": str(job.id),
                    "block_id": str(job.block_id),
                    "status": "interrupted",
                },
            )

        for source in sources:
            source.status = "failed"
            source.error_code = "interrupted"
            if source.study_id is not None:
                add_event(
                    source.study_id,
                    None,
                    "source.status",
                    {
                        "source_id": str(source.id),
                        "status": "failed",
                        "error_code": "interrupted",
                    },
                )

    for study_id in changed_studies:
        await wake_channel.poke(study_id)
    return tuple(promoted)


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
