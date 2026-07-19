from datetime import UTC, datetime
from typing import Literal, cast
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.runs.models import InteractionEvent, Run
from app.runs.schemas import InteractionKind, InteractionReceipt


async def claim_unconsumed_interactions(session: AsyncSession, *, run: Run) -> None:
    events = tuple(
        (
            await session.scalars(
                select(InteractionEvent)
                .where(
                    InteractionEvent.study_id == run.study_id,
                    InteractionEvent.consumed_at.is_(None),
                    InteractionEvent.claimed_by_run_id.is_(None),
                )
                .order_by(InteractionEvent.occurred_at, InteractionEvent.event_id)
                .with_for_update()
            )
        ).all()
    )
    if not events:
        return
    now = datetime.now(UTC)
    for event in events:
        event.claimed_by_run_id = run.id
        event.claimed_at = now


async def consume_claimed_interactions(session: AsyncSession, *, run_id: UUID) -> None:
    events = tuple(
        (
            await session.scalars(
                select(InteractionEvent)
                .where(
                    InteractionEvent.claimed_by_run_id == run_id,
                    InteractionEvent.consumed_at.is_(None),
                )
                .with_for_update()
            )
        ).all()
    )
    if not events:
        return
    now = datetime.now(UTC)
    for event in events:
        event.consumed_at = now


async def release_claimed_interactions(session: AsyncSession, *, run_id: UUID) -> None:
    events = tuple(
        (
            await session.scalars(
                select(InteractionEvent)
                .where(
                    InteractionEvent.claimed_by_run_id == run_id,
                    InteractionEvent.consumed_at.is_(None),
                )
                .with_for_update()
            )
        ).all()
    )
    for event in events:
        event.claimed_by_run_id = None
        event.claimed_at = None


def interaction_state(event: InteractionEvent) -> dict[str, object]:
    if event.kind == "quiz_answer":
        answer = event.payload.get("answer")
        correct = event.payload.get("correct")
        if not isinstance(answer, str) or not isinstance(correct, bool):
            raise RuntimeError("quiz interaction payload is invalid")
        return {
            "answered": True,
            "answer": answer,
            "correct": correct,
            "revealed": True,
        }
    if event.kind == "predict_reveal_flip":
        return {"revealed": True}
    raise RuntimeError(f"unsupported interaction kind: {event.kind}")


def interaction_projection_payload(event: InteractionEvent) -> dict[str, object]:
    return {
        "event_id": str(event.event_id),
        "block_id": str(event.block_id),
        "block_revision": event.block_revision,
        "kind": event.kind,
        "state": interaction_state(event),
    }


def interaction_receipt(event: InteractionEvent, *, run_id: UUID | None) -> InteractionReceipt:
    return InteractionReceipt(
        study_id=event.study_id,
        event_id=event.event_id,
        block_id=event.block_id,
        block_revision=event.block_revision,
        kind=cast(InteractionKind, event.kind),
        delivery=cast(Literal["queued", "immediate"], event.delivery),
        state=interaction_state(event),
        run_id=run_id,
    )
