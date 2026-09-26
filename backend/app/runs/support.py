from collections.abc import Sequence
from typing import cast
from uuid import UUID

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.canvas.models import CanvasBlock
from app.core.exceptions import BadRequestError, NotFoundError
from app.runs.models import Run, RunEvent
from app.runs.schemas import MessageReceipt
from app.sources.models import Source
from app.studies.models import UNTITLED_STUDY_TITLE, Study, StudyMessage


async def lock_owned_study(session: AsyncSession, *, user_id: UUID, study_id: UUID) -> Study:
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
    return study


async def validate_pinned_block(
    session: AsyncSession,
    study_id: UUID,
    block_id: UUID | None,
) -> None:
    if block_id is None:
        return
    exists = await session.scalar(
        select(CanvasBlock.id).where(CanvasBlock.id == block_id, CanvasBlock.study_id == study_id)
    )
    if exists is None:
        raise BadRequestError("pinned_block_id does not belong to the study")


async def validated_message_sources(
    session: AsyncSession, *, user_id: UUID, study: Study, source_ids: tuple[UUID, ...]
) -> tuple[Source, ...]:
    if not source_ids:
        return ()
    if len(source_ids) != len(set(source_ids)):
        raise BadRequestError("source_ids must not contain duplicates")
    ownership = Source.study_id == study.id
    if study.topic_id is not None:
        ownership = or_(ownership, Source.topic_id == study.topic_id)
    rows = (
        await session.scalars(
            select(Source)
            .where(
                Source.id.in_(source_ids),
                Source.user_id == user_id,
                Source.deleted_at.is_(None),
                ownership,
            )
            .with_for_update(read=True)
        )
    ).all()
    by_id = {row.id: row for row in rows}
    if len(by_id) != len(source_ids):
        raise BadRequestError("source_ids must belong to this study or its topic")
    return tuple(by_id[source_id] for source_id in source_ids)


async def receipt_for_run(session: AsyncSession, run: Run) -> MessageReceipt:
    message = await session.scalar(
        select(StudyMessage).where(StudyMessage.run_id == run.id, StudyMessage.role == "user")
    )
    if message is None:
        raise RuntimeError("A message-triggered run must retain its user message")
    return MessageReceipt(
        study_id=run.study_id,
        message_id=message.id,
        message_seq=message.seq,
        run_id=run.id,
        run_seq=run.run_seq,
    )


async def next_run_seq(session: AsyncSession, study_id: UUID) -> int:
    current = await session.scalar(
        select(func.coalesce(func.max(Run.run_seq), 0)).where(Run.study_id == study_id)
    )
    return cast(int, current) + 1


async def next_message_seq(session: AsyncSession, study_id: UUID) -> int:
    current = await session.scalar(
        select(func.coalesce(func.max(StudyMessage.seq), 0)).where(StudyMessage.study_id == study_id)
    )
    return cast(int, current) + 1


async def next_event_seq(session: AsyncSession, study_id: UUID) -> int:
    current = await session.scalar(
        select(func.coalesce(func.max(RunEvent.event_seq), 0)).where(RunEvent.study_id == study_id)
    )
    return cast(int, current) + 1


async def acquired_study_title(session: AsyncSession, study: Study) -> str | None:
    """Name a still-untitled study after its first heading or validated plan."""
    if study.title != UNTITLED_STUDY_TITLE:
        return None
    heading = await session.scalar(
        select(CanvasBlock)
        .where(CanvasBlock.study_id == study.id, CanvasBlock.type == "heading")
        .order_by(CanvasBlock.position)
        .limit(1)
    )
    if heading is not None:
        text = heading.payload.get("text")
        return text if isinstance(text, str) else None
    plan = await session.scalar(
        select(CanvasBlock)
        .where(
            CanvasBlock.study_id == study.id,
            CanvasBlock.type == "plan",
            CanvasBlock.status == "active",
            CanvasBlock.payload["status"].astext == "validated",
        )
        .order_by(CanvasBlock.position)
        .limit(1)
    )
    if plan is None:
        return None
    title = plan.payload.get("title")
    return title if isinstance(title, str) and title.strip() else None


def message_payload(message: StudyMessage, sources: Sequence[Source] = ()) -> dict[str, object]:
    return {
        "id": str(message.id),
        "seq": message.seq,
        "run_id": str(message.run_id) if message.run_id is not None else None,
        "role": message.role,
        "content": message.content,
        "pinned_block_id": str(message.pinned_block_id) if message.pinned_block_id is not None else None,
        "attachments": [
            {"id": str(source.id), "filename": source.filename, "removed": source.deleted_at is not None}
            for source in sources
        ],
        "created_at": message.created_at.isoformat(),
    }


def study_compacted_payload(
    *,
    through_run_seq: int,
    through_message_seq: int,
    compacted_runs: int,
) -> dict[str, object]:
    return {
        "through_run_seq": through_run_seq,
        "through_message_seq": through_message_seq,
        "stats": {"compacted_runs": compacted_runs},
    }


def run_started_payload(run: Run) -> dict[str, object]:
    return {
        "run_id": str(run.id),
        "run_seq": run.run_seq,
        "trigger": run.trigger,
        "status": "running",
    }


def run_terminal_payload(run: Run, *, status: str) -> dict[str, object]:
    payload: dict[str, object] = {
        "run_id": str(run.id),
        "run_seq": run.run_seq,
        "trigger": run.trigger,
        "status": status,
    }
    if status == "failed":
        payload["error"] = {
            "code": run.error_code or "run_execution_failed",
            "message": run.error_detail or "The run could not be completed.",
            "retryable": True,
        }
    return payload
