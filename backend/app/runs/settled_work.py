"""Background work that settled after the Tutor last spoke, and the turn that reports it.

Nothing records delivery: work is news to a run when it settled after the last completed run started,
because that run's projection was built before it.
"""

from datetime import UTC, datetime
from uuid import UUID, uuid4

from defusedxml import ElementTree
from sqlalchemy import Text, and_, cast, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.deps import SettledWork
from app.canvas.models import CanvasBlock, IllustrationJob
from app.runs.models import Run, RunEvent
from app.runs.support import next_event_seq, next_run_seq, run_started_payload
from app.sources.models import Source
from app.studies.models import StudyMessage

SETTLED_WORK_TRIGGER = "work_settled"


async def settled_work(session: AsyncSession, *, study_id: UUID, run_seq: int) -> tuple[SettledWork, ...]:
    """News for one run: what settled since the last run that completed before it."""
    heard_until = await session.scalar(
        select(func.max(Run.started_at)).where(
            Run.study_id == study_id, Run.run_seq < run_seq, Run.status == "completed"
        )
    )
    return await _settled_since(session, study_id=study_id, heard_until=heard_until)


async def start_settled_work_run(session: AsyncSession, *, study_id: UUID) -> UUID | None:
    """Give the Tutor a turn for unreported work once the Study is quiet. The caller locks the Study."""
    busy = await session.scalar(
        select(Run.id)
        .where(Run.study_id == study_id, Run.status.in_(("running", "cancel_requested", "queued")))
        .limit(1)
    )
    drawing = await session.scalar(
        select(IllustrationJob.id)
        .where(IllustrationJob.study_id == study_id, IllustrationJob.status.in_(("queued", "running")))
        .limit(1)
    )
    if busy is not None or drawing is not None:
        return None
    # A report that failed or was cancelled is not retried on its own; the next learner turn carries it.
    heard_until = await session.scalar(
        select(func.max(Run.started_at)).where(
            Run.study_id == study_id,
            or_(Run.status == "completed", Run.trigger == SETTLED_WORK_TRIGGER),
        )
    )
    if not await _settled_since(session, study_id=study_id, heard_until=heard_until):
        return None
    now = datetime.now(UTC)
    run = Run(
        id=uuid4(),
        study_id=study_id,
        run_seq=await next_run_seq(session, study_id),
        trigger=SETTLED_WORK_TRIGGER,
        status="running",
        model_messages=[],
        schema_version=1,
        started_at=now,
        created_at=now,
        updated_at=now,
    )
    event_seq = await next_event_seq(session, study_id)
    session.add(run)
    await session.flush()
    session.add(
        RunEvent(
            study_id=study_id,
            event_seq=event_seq,
            run_id=run.id,
            kind="run.started",
            payload=run_started_payload(run),
            created_at=now,
        )
    )
    return run.id


async def _settled_since(
    session: AsyncSession, *, study_id: UUID, heard_until: datetime | None
) -> tuple[SettledWork, ...]:
    # Before any completed turn the Tutor has promised nothing.
    if heard_until is None:
        return ()
    blocks = (
        await session.scalars(
            select(CanvasBlock)
            .join(IllustrationJob, IllustrationJob.block_id == CanvasBlock.id)
            .where(
                CanvasBlock.study_id == study_id,
                CanvasBlock.status.in_(("active", "degraded")),
                IllustrationJob.status.in_(("succeeded", "failed")),
                IllustrationJob.completed_at > heard_until,
                # The swap advances the revision once; a block rewritten since is no longer this job's news.
                CanvasBlock.revision == IllustrationJob.expected_block_revision + 1,
            )
            .order_by(CanvasBlock.position)
        )
    ).all()
    sources = (
        await session.scalars(
            select(Source)
            .join(
                StudyMessage,
                and_(StudyMessage.study_id == study_id, Source.id == StudyMessage.source_ids.any_()),
            )
            .join(Run, and_(Run.id == StudyMessage.run_id, Run.status == "completed"))
            .join(
                RunEvent,
                and_(
                    RunEvent.study_id == study_id,
                    RunEvent.kind == "source.status",
                    RunEvent.payload["source_id"].astext == cast(Source.id, Text),
                    RunEvent.payload["status"].astext == Source.status,
                ),
            )
            .where(
                Source.status.in_(("ready", "failed")),
                Source.deleted_at.is_(None),
                RunEvent.created_at > heard_until,
                RunEvent.created_at > Run.started_at,
            )
            .order_by(Source.created_at)
            .distinct()
        )
    ).all()
    return (*(_drawing(block) for block in blocks), *(_source(source) for source in sources))


def _drawing(block: CanvasBlock) -> SettledWork:
    ready = block.status == "active"
    title = block.payload.get("title")
    alt_text = block.payload.get("alt_text")
    svg = block.payload.get("svg")
    return SettledWork(
        kind="drawing",
        outcome="ready" if ready else "failed",
        block_id=block.id,
        title=title if isinstance(title, str) and title else block.semantic_label,
        shows=alt_text if ready and isinstance(alt_text, str) else None,
        labels=_svg_labels(svg) if ready and isinstance(svg, str) else (),
        learner_sees=None if ready else ("previous_drawing" if svg else "text_instead"),
    )


def _source(source: Source) -> SettledWork:
    return SettledWork(
        kind="source",
        outcome="ready" if source.status == "ready" else "failed",
        block_id=None,
        title=source.filename,
        shows=None,
        labels=(),
        learner_sees=None,
    )


def _svg_labels(svg: str) -> tuple[str, ...]:
    # The stored markup already passed the sanitizer.
    texts = (
        " ".join("".join(node.itertext()).split())
        for node in ElementTree.fromstring(svg).iter()
        if node.tag.rpartition("}")[2] == "text"
    )
    return tuple(dict.fromkeys(text for text in texts if text))[:40]
