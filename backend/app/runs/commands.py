from dataclasses import dataclass
from datetime import UTC, datetime
from typing import cast
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.canvas.models import CanvasBlock
from app.canvas.schemas import PredictRevealBlock, QuizBlock
from app.core.exceptions import (
    BadRequestError,
    ConflictError,
    InteractionAlreadyRecordedError,
    NotFoundError,
    StaleBlockRevisionError,
)
from app.core.wake_channel import StudyWakeChannel
from app.runs.interactions import interaction_projection_payload, interaction_receipt
from app.runs.models import InteractionEvent, Run, RunEvent
from app.runs.schemas import (
    CancelRunReceipt,
    InteractionReceipt,
    MessageReceipt,
    RunStatus,
    SendMessageCommand,
    SubmitInteractionCommand,
)
from app.runs.support import (
    lock_owned_study,
    message_payload,
    next_event_seq,
    next_message_seq,
    next_run_seq,
    receipt_for_run,
    run_started_payload,
    run_terminal_payload,
    validate_pinned_block,
    validated_message_sources,
)
from app.sources.models import Source
from app.studies.models import UNDETERMINED_LANGUAGE, UNTITLED_STUDY_TITLE, Study, StudyMessage


@dataclass(frozen=True)
class CreatedStudy:
    study_id: UUID
    run_id: UUID


@dataclass(frozen=True)
class CreatedStudyWithSource:
    study_id: UUID
    source_id: UUID
    run_id: UUID | None


@dataclass(frozen=True)
class SubmittedTurn:
    receipt: MessageReceipt
    start_run_id: UUID | None
    cancel_run_id: UUID | None


@dataclass(frozen=True)
class SubmittedInteraction:
    receipt: InteractionReceipt
    start_run_id: UUID | None
    cancel_run_id: UUID | None


@dataclass(frozen=True)
class CancelledRun:
    receipt: CancelRunReceipt
    signal_run_id: UUID | None


class RunCommands:
    def __init__(
        self,
        *,
        session_factory: async_sessionmaker[AsyncSession],
        wake_channel: StudyWakeChannel,
    ) -> None:
        self._session_factory = session_factory
        self._wake_channel = wake_channel

    async def create_study(self, *, user_id: UUID, message: str) -> CreatedStudy:
        content = message.strip()
        if not content:
            raise BadRequestError("message must not be blank")

        now = datetime.now(UTC)
        study_id = uuid4()
        run_id = uuid4()
        message_id = uuid4()
        async with self._session_factory() as session, session.begin():
            study = Study(
                id=study_id,
                user_id=user_id,
                title=UNTITLED_STUDY_TITLE,
                language=UNDETERMINED_LANGUAGE,
                canvas_version=0,
                last_activity_at=now,
                created_at=now,
                updated_at=now,
            )
            run = Run(
                id=run_id,
                study_id=study_id,
                run_seq=1,
                trigger="message",
                status="running",
                client_message_id=uuid4(),
                model_messages=[],
                schema_version=1,
                started_at=now,
                created_at=now,
                updated_at=now,
            )
            user_message = StudyMessage(
                id=message_id,
                study_id=study_id,
                seq=1,
                run_id=run_id,
                role="user",
                content=content,
                created_at=now,
            )
            session.add(study)
            await session.flush()
            session.add(run)
            await session.flush()
            session.add_all(
                [
                    user_message,
                    RunEvent(
                        study_id=study_id,
                        event_seq=1,
                        run_id=run_id,
                        kind="chat.message",
                        payload=message_payload(user_message),
                        created_at=now,
                    ),
                    RunEvent(
                        study_id=study_id,
                        event_seq=2,
                        run_id=run_id,
                        kind="run.started",
                        payload=run_started_payload(run),
                        created_at=now,
                    ),
                ]
            )

        await self._wake_channel.poke(study_id)
        return CreatedStudy(study_id=study_id, run_id=run_id)

    async def create_study_with_source(
        self,
        *,
        study_id: UUID,
        user_id: UUID,
        message: str | None,
        source: Source,
    ) -> CreatedStudyWithSource:
        # A first message that depends on the upload remains queued until the source is ready.
        content = message.strip() if message is not None else None
        now = datetime.now(UTC)
        run_id: UUID | None = None
        async with self._session_factory() as session, session.begin():
            study = Study(
                id=study_id,
                user_id=user_id,
                title=UNTITLED_STUDY_TITLE,
                language=UNDETERMINED_LANGUAGE,
                canvas_version=0,
                last_activity_at=now,
                created_at=now,
                updated_at=now,
            )
            session.add(study)
            await session.flush()
            session.add(source)
            if content:
                run_id = uuid4()
                run = Run(
                    id=run_id,
                    study_id=study_id,
                    run_seq=1,
                    trigger="message",
                    status="queued",
                    client_message_id=uuid4(),
                    model_messages=[],
                    schema_version=1,
                    started_at=None,
                    created_at=now,
                    updated_at=now,
                )
                session.add(run)
                await session.flush()
                user_message = StudyMessage(
                    id=uuid4(),
                    study_id=study_id,
                    seq=1,
                    run_id=run_id,
                    role="user",
                    content=content,
                    source_ids=[source.id],
                    created_at=now,
                )
                session.add_all(
                    [
                        user_message,
                        RunEvent(
                            study_id=study_id,
                            event_seq=1,
                            run_id=run_id,
                            kind="chat.message",
                            payload=message_payload(user_message, (source,)),
                            created_at=now,
                        ),
                    ]
                )
        return CreatedStudyWithSource(study_id=study_id, source_id=source.id, run_id=run_id)

    async def attach_source(self, *, user_id: UUID, study_id: UUID, source: Source) -> UUID:
        async with self._session_factory() as session, session.begin():
            await lock_owned_study(session, user_id=user_id, study_id=study_id)
            session.add(source)
        return source.id

    async def send_message(
        self,
        *,
        user_id: UUID,
        study_id: UUID,
        command: SendMessageCommand,
    ) -> SubmittedTurn:
        changed = False
        start_run_id: UUID | None = None
        cancel_run_id: UUID | None = None
        async with self._session_factory() as session, session.begin():
            study = await lock_owned_study(session, user_id=user_id, study_id=study_id)
            existing = await session.scalar(
                select(Run).where(
                    Run.study_id == study_id,
                    Run.client_message_id == command.client_message_id,
                )
            )
            if existing is not None:
                receipt = await receipt_for_run(session, existing)
            else:
                await validate_pinned_block(session, study_id, command.pinned_block_id)
                sources = await validated_message_sources(
                    session, user_id=user_id, study=study, source_ids=command.source_ids
                )
                active = await session.scalar(
                    select(Run)
                    .where(
                        Run.study_id == study_id,
                        Run.status.in_(("running", "cancel_requested")),
                    )
                    .order_by(Run.run_seq)
                    .limit(1)
                )
                run_seq = await next_run_seq(session, study_id)
                message_seq = await next_message_seq(session, study_id)
                event_seq = await next_event_seq(session, study_id)
                now = datetime.now(UTC)
                run_id = uuid4()
                message_id = uuid4()
                status = "queued" if active is not None else "running"
                run = Run(
                    id=run_id,
                    study_id=study_id,
                    run_seq=run_seq,
                    trigger="message",
                    status=status,
                    client_message_id=command.client_message_id,
                    model_messages=[],
                    schema_version=1,
                    started_at=now if status == "running" else None,
                    created_at=now,
                    updated_at=now,
                )
                user_message = StudyMessage(
                    id=message_id,
                    study_id=study_id,
                    seq=message_seq,
                    run_id=run_id,
                    role="user",
                    content=command.content,
                    pinned_block_id=command.pinned_block_id,
                    source_ids=list(command.source_ids),
                    created_at=now,
                )
                events = [
                    RunEvent(
                        study_id=study_id,
                        event_seq=event_seq,
                        run_id=run_id,
                        kind="chat.message",
                        payload=message_payload(user_message, sources),
                        created_at=now,
                    )
                ]
                if active is not None:
                    if active.status == "running":
                        active.status = "cancel_requested"
                    cancel_run_id = active.id
                else:
                    event_seq += 1
                    events.append(
                        RunEvent(
                            study_id=study_id,
                            event_seq=event_seq,
                            run_id=run_id,
                            kind="run.started",
                            payload=run_started_payload(run),
                            created_at=now,
                        )
                    )
                    start_run_id = run_id
                study.last_activity_at = now
                session.add(run)
                await session.flush()
                session.add_all([user_message, *events])
                receipt = MessageReceipt(
                    study_id=study_id,
                    message_id=message_id,
                    message_seq=message_seq,
                    run_id=run_id,
                    run_seq=run_seq,
                )
                changed = True

        if changed:
            await self._wake_channel.poke(study_id)
        return SubmittedTurn(
            receipt=receipt,
            start_run_id=start_run_id,
            cancel_run_id=cancel_run_id,
        )

    async def cancel_run(self, *, user_id: UUID, run_id: UUID) -> CancelledRun:
        study_id: UUID | None = None
        signal_run_id: UUID | None = None
        changed = False
        async with self._session_factory() as session, session.begin():
            row = (
                await session.execute(
                    select(Study, Run)
                    .join(Run, Run.study_id == Study.id)
                    .where(
                        Run.id == run_id,
                        Study.user_id == user_id,
                        Study.deleted_at.is_(None),
                    )
                    .with_for_update(of=Study)
                )
            ).one_or_none()
            if row is None:
                raise NotFoundError("Run", str(run_id))
            study, run = row
            study_id = study.id
            now = datetime.now(UTC)
            if run.status == "running":
                run.status = "cancel_requested"
                signal_run_id = run.id
                changed = True
            elif run.status == "queued":
                run.status = "cancelled"
                run.completed_at = now
                event_seq = await next_event_seq(session, study.id)
                session.add(
                    RunEvent(
                        study_id=study.id,
                        event_seq=event_seq,
                        run_id=run.id,
                        kind="run.completed",
                        payload=run_terminal_payload(run, status="cancelled"),
                        created_at=now,
                    )
                )
                changed = True
            elif run.status == "cancel_requested":
                signal_run_id = run.id
            receipt = CancelRunReceipt(run_id=run.id, status=cast(RunStatus, run.status))

        if changed and study_id is not None:
            await self._wake_channel.poke(study_id)
        return CancelledRun(receipt=receipt, signal_run_id=signal_run_id)

    async def submit_interaction(
        self,
        *,
        user_id: UUID,
        study_id: UUID,
        command: SubmitInteractionCommand,
    ) -> SubmittedInteraction:
        start_run_id: UUID | None = None
        cancel_run_id: UUID | None = None
        async with self._session_factory() as session, session.begin():
            study = await lock_owned_study(session, user_id=user_id, study_id=study_id)
            existing = await session.get(InteractionEvent, command.event_id)
            if existing is not None:
                if existing.study_id != study_id:
                    raise ConflictError("event_id is already used by another study")
                recorded_block = await session.get(CanvasBlock, existing.block_id)
                if recorded_block is None:
                    raise NotFoundError("Canvas block", str(existing.block_id))
                return SubmittedInteraction(
                    receipt=interaction_receipt(
                        existing,
                        recorded_block,
                        run_id=_event_run_id(existing),
                    ),
                    start_run_id=None,
                    cancel_run_id=None,
                )

            block = await session.scalar(
                select(CanvasBlock).where(
                    CanvasBlock.id == command.block_id,
                    CanvasBlock.study_id == study_id,
                )
            )
            if block is None:
                raise NotFoundError("Canvas block", str(command.block_id))
            if block.revision != command.block_revision:
                raise StaleBlockRevisionError(
                    "block_revision is stale",
                    detail={
                        "block_id": str(block.id),
                        "expected_revision": command.block_revision,
                        "current_revision": block.revision,
                    },
                )

            state, delivery = _interaction_outcome(block, command)
            attempted = await session.scalar(
                select(InteractionEvent.event_id)
                .where(
                    InteractionEvent.block_id == block.id,
                    InteractionEvent.block_revision == block.revision,
                    InteractionEvent.kind.in_(("quiz_answer", "predict_reveal_flip")),
                )
                .with_for_update()
            )
            if attempted is not None:
                raise InteractionAlreadyRecordedError(
                    "this block revision already has a recorded interaction",
                    detail={"block_id": str(block.id), "block_revision": block.revision},
                )

            now = datetime.now(UTC)
            run: Run | None = None
            active = await session.scalar(
                select(Run)
                .where(
                    Run.study_id == study_id,
                    Run.status.in_(("running", "cancel_requested")),
                )
                .order_by(Run.run_seq)
                .limit(1)
            )
            if delivery == "immediate":
                if active is None:
                    run = _interaction_run(
                        study_id=study_id,
                        run_seq=await next_run_seq(session, study_id),
                        status="running",
                        now=now,
                    )
                    start_run_id = run.id
                else:
                    if active.status == "running":
                        active.status = "cancel_requested"
                    cancel_run_id = active.id
                    run = await session.scalar(
                        select(Run)
                        .where(
                            Run.study_id == study_id,
                            Run.status == "queued",
                            Run.trigger == "interaction",
                        )
                        .order_by(Run.run_seq)
                        .limit(1)
                    )
                    if run is None:
                        run = _interaction_run(
                            study_id=study_id,
                            run_seq=await next_run_seq(session, study_id),
                            status="queued",
                            now=now,
                        )

            event = InteractionEvent(
                event_id=command.event_id,
                study_id=study_id,
                block_id=block.id,
                block_revision=block.revision,
                kind=command.kind,
                payload={**state, "run_id": str(run.id) if run is not None else None},
                delivery=delivery,
                occurred_at=now,
                created_at=now,
                updated_at=now,
            )
            session.add(event)
            if run is not None:
                session.add(run)
                await session.flush()

            event_seq = await next_event_seq(session, study_id)
            events = [
                RunEvent(
                    study_id=study_id,
                    event_seq=event_seq,
                    run_id=None,
                    kind="interaction.recorded",
                    payload=interaction_projection_payload(event, block),
                    created_at=now,
                )
            ]
            if run is not None and run.status == "running":
                events.append(
                    RunEvent(
                        study_id=study_id,
                        event_seq=event_seq + 1,
                        run_id=run.id,
                        kind="run.started",
                        payload=run_started_payload(run),
                        created_at=now,
                    )
                )
            study.last_activity_at = now
            session.add_all(events)
            receipt = interaction_receipt(event, block, run_id=run.id if run is not None else None)

        await self._wake_channel.poke(study_id)
        return SubmittedInteraction(
            receipt=receipt,
            start_run_id=start_run_id,
            cancel_run_id=cancel_run_id,
        )


def _interaction_outcome(
    block: CanvasBlock,
    command: SubmitInteractionCommand,
) -> tuple[dict[str, object], str]:
    payload = {"type": block.type, **block.payload}
    if command.kind == "quiz_answer":
        if block.type != "quiz":
            raise BadRequestError("quiz_answer requires a quiz block")
        quiz = QuizBlock.model_validate(payload)
        if quiz.quiz_type == "open":
            raise BadRequestError("open quiz answers must be sent as study messages")
        if quiz.correct_answer is None:
            raise RuntimeError("closed quiz is missing a correct answer")
        correct = command.payload.answer.strip().lower() == quiz.correct_answer.strip().lower()
        # The check already revealed the answer; the miss stays queued for the next learner turn.
        return {"answer": command.payload.answer, "correct": correct}, "queued"
    if block.type != "predict_reveal":
        raise BadRequestError("predict_reveal_flip requires a predict_reveal block")
    PredictRevealBlock.model_validate(payload)
    return {}, "queued"


def _interaction_run(
    *,
    study_id: UUID,
    run_seq: int,
    status: str,
    now: datetime,
) -> Run:
    return Run(
        id=uuid4(),
        study_id=study_id,
        run_seq=run_seq,
        trigger="interaction",
        status=status,
        model_messages=[],
        schema_version=1,
        started_at=now if status == "running" else None,
        created_at=now,
        updated_at=now,
    )


def _event_run_id(event: InteractionEvent) -> UUID | None:
    value = event.payload.get("run_id")
    if not isinstance(value, str):
        return None
    return UUID(value)
