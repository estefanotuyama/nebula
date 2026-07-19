from dataclasses import dataclass
from datetime import UTC, datetime
from typing import cast
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.exceptions import BadRequestError, NotFoundError
from app.core.wake_channel import StudyWakeChannel
from app.runs.models import Run, RunEvent
from app.runs.schemas import CancelRunReceipt, MessageReceipt, RunStatus, SendMessageCommand
from app.runs.support import (
    lock_owned_study,
    message_payload,
    next_event_seq,
    next_message_seq,
    next_run_seq,
    receipt_for_run,
    run_started_payload,
    run_terminal_payload,
    study_title,
    validate_pinned_block,
)
from app.studies.models import Study, StudyMessage


@dataclass(frozen=True)
class CreatedStudy:
    study_id: UUID
    run_id: UUID


@dataclass(frozen=True)
class SubmittedTurn:
    receipt: MessageReceipt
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
                title=study_title(content),
                language="und",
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
                    created_at=now,
                )
                events = [
                    RunEvent(
                        study_id=study_id,
                        event_seq=event_seq,
                        run_id=run_id,
                        kind="chat.message",
                        payload=message_payload(user_message),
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
