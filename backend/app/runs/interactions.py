from datetime import UTC, datetime
from typing import Literal, cast
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.canvas.models import CanvasBlock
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
    """Project the recorded attempt itself."""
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


# The answer key is stripped from every block payload the client receives, so this projection is what
# carries it back: after the attempt, and only for the revision that was attempted.
def learner_interaction_state(event: InteractionEvent, block: CanvasBlock) -> dict[str, object]:
    """Project what the learner's client is shown about an attempt."""
    state = interaction_state(event)
    key = block.payload.get("correct_answer")
    if event.kind == "quiz_answer" and block.revision == event.block_revision and isinstance(key, str):
        state["correct_answer"] = key
    return state


# The digest names the block; the card the learner just saw lives on the row. Decision 2 teaches the
# distinction the chosen answer missed, so this revision's question, options, key, and explanation
# ride the signal — the same join the client already uses for the key — rather than a second
# inspect_canvas. The key never becomes a learner chat message.
def tutor_interaction_state(event: InteractionEvent, block: CanvasBlock) -> dict[str, object]:
    """Project the attempt plus this revision's card, which is what the model window is told."""
    state = learner_interaction_state(event, block)
    if event.kind != "quiz_answer" or block.revision != event.block_revision:
        return state
    question = block.payload.get("question")
    if isinstance(question, str):
        state["question"] = question
    options = block.payload.get("options")
    if isinstance(options, list) and all(isinstance(option, str) for option in options):
        state["options"] = list(options)
    explanation = block.payload.get("explanation")
    if isinstance(explanation, str):
        state["explanation"] = explanation
    return state


def interaction_projection_payload(event: InteractionEvent, block: CanvasBlock) -> dict[str, object]:
    return {
        "event_id": str(event.event_id),
        "block_id": str(event.block_id),
        "block_revision": event.block_revision,
        "kind": event.kind,
        "state": learner_interaction_state(event, block),
    }


def interaction_receipt(
    event: InteractionEvent,
    block: CanvasBlock,
    *,
    run_id: UUID | None,
) -> InteractionReceipt:
    return InteractionReceipt(
        study_id=event.study_id,
        event_id=event.event_id,
        block_id=event.block_id,
        block_revision=event.block_revision,
        kind=cast(InteractionKind, event.kind),
        delivery=cast(Literal["queued", "immediate"], event.delivery),
        state=learner_interaction_state(event, block),
        run_id=run_id,
    )
