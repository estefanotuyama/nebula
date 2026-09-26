from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Literal, cast
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.exceptions import ConflictError, NotFoundError
from app.core.wake_channel import StudyWakeChannel
from app.memory.models import LearnerNote
from app.memory.schemas import (
    LearnerNoteState,
    LearnerNoteView,
    MemoryBasis,
    MemoryKind,
    MemoryMutationReceipt,
    MemoryScope,
    MemoryStatus,
    MemoryUndoReceipt,
)
from app.plans.models import PlanItem
from app.runs.models import RunEvent
from app.runs.support import lock_owned_study, next_event_seq
from app.studies.models import UNDETERMINED_LANGUAGE, Study

USER_MEMORY_INJECTION_CAP = 10
TOPIC_MEMORY_INJECTION_CAP = 12
TOPIC_ACTIVE_MEMORY_CAP = 100

# Learner language is a user-scoped preference. This reserves the concept_key so the application
# can find that note without reading prose: the upsert identity is
# (scope, concept_key, kind), which makes the three together a single row per learner.
LANGUAGE_NOTE_KEY = "language"


@dataclass(frozen=True)
class MemoryMutation:
    receipt: MemoryMutationReceipt


class MemoryService:
    def __init__(
        self,
        *,
        session_factory: async_sessionmaker[AsyncSession],
        wake_channel: StudyWakeChannel,
    ) -> None:
        self._session_factory = session_factory
        self._wake_channel = wake_channel

    async def remember_note(
        self,
        *,
        study_id: UUID,
        user_id: UUID,
        run_id: UUID,
        scope: MemoryScope,
        kind: MemoryKind,
        concept_key: str,
        observation: str,
        basis: MemoryBasis,
    ) -> MemoryMutationReceipt:
        changed = False
        async with self._session_factory() as session, session.begin():
            study = await lock_owned_study(session, user_id=user_id, study_id=study_id)
            topic_id = _scope_topic_id(study, scope)
            note = await _note_for_identity(
                session,
                user_id=user_id,
                scope=scope,
                topic_id=topic_id,
                concept_key=concept_key,
                kind=kind,
            )
            before = _note_state(note) if note is not None else None
            now = datetime.now(UTC)
            if note is None:
                await _enforce_topic_active_cap(session, scope=scope, topic_id=topic_id)
                note = LearnerNote(
                    user_id=user_id,
                    scope=scope,
                    topic_id=topic_id,
                    concept_key=concept_key,
                    kind=kind,
                    observation=observation,
                    basis=basis,
                    status="active",
                    evidence_refs=[],
                    last_observed_at=now,
                )
                session.add(note)
            else:
                note.observation = observation
                note.basis = basis
                note.status = "active"
                note.last_observed_at = now
            await session.flush()
            receipt = await _record_mutation(
                session,
                study=study,
                run_id=run_id,
                action="upsert",
                note=note,
                before=before,
                reason=None,
            )
            changed = True
        if changed:
            await self._wake_channel.poke(study_id)
        return receipt

    async def resolve_note(
        self,
        *,
        study_id: UUID,
        user_id: UUID,
        run_id: UUID,
        note_id: UUID,
        reason: str,
    ) -> MemoryMutationReceipt:
        changed = False
        async with self._session_factory() as session, session.begin():
            study = await lock_owned_study(session, user_id=user_id, study_id=study_id)
            note = await session.scalar(
                select(LearnerNote)
                .where(LearnerNote.id == note_id, LearnerNote.user_id == user_id)
                .with_for_update()
            )
            if note is None:
                raise NotFoundError("Learner note", str(note_id))
            if note.scope == "topic" and note.topic_id != study.topic_id:
                raise ConflictError("learner note does not belong to this study's topic")
            before = _note_state(note)
            note.status = "resolved"
            note.last_observed_at = datetime.now(UTC)
            await session.flush()
            receipt = await _record_mutation(
                session,
                study=study,
                run_id=run_id,
                action="resolve",
                note=note,
                before=before,
                reason=reason,
            )
            changed = True
        if changed:
            await self._wake_channel.poke(study_id)
        return receipt

    async def projected_notes(
        self, *, study_id: UUID, user_id: UUID
    ) -> tuple[tuple[LearnerNoteView, ...], tuple[LearnerNoteView, ...], str]:
        async with self._session_factory() as session:
            study = await session.scalar(
                select(Study).where(
                    Study.id == study_id, Study.user_id == user_id, Study.deleted_at.is_(None)
                )
            )
            if study is None:
                raise NotFoundError("Study", str(study_id))
            user_notes, topic_notes, language = await select_projected_memory(session, study)
            return (
                tuple(learner_note_view(note) for note in user_notes),
                tuple(learner_note_view(note) for note in topic_notes),
                language,
            )

    async def undo_event(self, *, user_id: UUID, event_id: int) -> MemoryUndoReceipt:
        changed = False
        study_id: UUID | None = None
        receipt: MemoryUndoReceipt | None = None
        async with self._session_factory() as session, session.begin():
            row = (
                await session.execute(
                    select(Study, RunEvent)
                    .join(RunEvent, RunEvent.study_id == Study.id)
                    .where(
                        RunEvent.id == event_id,
                        RunEvent.kind == "memory.updated",
                        Study.user_id == user_id,
                        Study.deleted_at.is_(None),
                    )
                    .with_for_update(of=Study)
                )
            ).one_or_none()
            if row is None:
                raise NotFoundError("Memory event", str(event_id))
            study, event = row
            study_id = study.id
            payload = event.payload
            if payload.get("action") == "undo":
                raise ConflictError("memory event cannot be undone")
            if payload.get("undone") is True:
                undo_event_seq = payload.get("undo_event_seq")
                if not isinstance(undo_event_seq, int):
                    raise RuntimeError("memory undo event is missing its event sequence")
                restored = _event_state(payload, "before")
                return MemoryUndoReceipt(
                    event_id=event_id,
                    event_seq=undo_event_seq,
                    restored_note=_view_from_state(restored) if restored is not None else None,
                    already_undone=True,
                )

            before = _event_state(payload, "before")
            after = _event_state(payload, "after")
            if after is None:
                raise ConflictError("memory event has no post-mutation state")
            current = await session.get(LearnerNote, after.id, with_for_update=True)
            if current is None or _note_state(current) != after:
                raise ConflictError("memory changed after this event and cannot be undone safely")
            if before is None:
                await session.delete(current)
                restored_view = None
            else:
                _restore_note(current, before)
                restored_view = _view_from_state(before)
            undo_event = RunEvent(
                study_id=study.id,
                event_seq=await next_event_seq(session, study.id),
                run_id=None,
                kind="memory.updated",
                payload={},
            )
            session.add(undo_event)
            await session.flush()
            undo_event.payload = {
                "action": "undo",
                "undone_event_id": event.id,
                "undoable": False,
                "note": restored_view.model_dump(mode="json") if restored_view is not None else None,
            }
            # Copy before assignment: SQLAlchemy's JSON value may otherwise retain the
            # same mutated object and not detect that the original mutation is undone.
            event.payload = {
                **payload,
                "undone": True,
                "undo_event_seq": undo_event.event_seq,
            }
            changed = True
            receipt = MemoryUndoReceipt(
                event_id=event_id,
                event_seq=undo_event.event_seq,
                restored_note=restored_view,
                already_undone=False,
            )
        if changed and study_id is not None:
            await self._wake_channel.poke(study_id)
        if receipt is None:
            raise RuntimeError("memory undo ended without a receipt")
        return receipt


async def select_active_notes(
    session: AsyncSession,
    *,
    user_id: UUID,
    scope: MemoryScope,
    topic_id: UUID | None,
) -> tuple[LearnerNote, ...]:
    statement = select(LearnerNote).where(
        LearnerNote.user_id == user_id,
        LearnerNote.scope == scope,
        LearnerNote.status == "active",
    )
    if scope == "user":
        statement = statement.where(LearnerNote.topic_id.is_(None))
    else:
        statement = statement.where(LearnerNote.topic_id == topic_id)
    return tuple((await session.scalars(statement)).all())


async def select_projected_memory(
    session: AsyncSession, study: Study
) -> tuple[tuple[LearnerNote, ...], tuple[LearnerNote, ...], str]:
    item_key = (
        await session.scalar(select(PlanItem.item_key).where(PlanItem.id == study.plan_item_id))
        if study.plan_item_id is not None
        else None
    )
    current_concept_keys = frozenset({item_key}) if item_key is not None else frozenset()
    active_user_notes = await select_active_notes(session, user_id=study.user_id, scope="user", topic_id=None)
    user_notes = rank_notes(active_user_notes, current_concept_keys=current_concept_keys)[
        :USER_MEMORY_INJECTION_CAP
    ]
    topic_notes = ()
    if study.topic_id is not None:
        topic_notes = rank_notes(
            await select_active_notes(session, user_id=study.user_id, scope="topic", topic_id=study.topic_id),
            current_concept_keys=current_concept_keys,
        )[:TOPIC_MEMORY_INJECTION_CAP]
    return user_notes, topic_notes, audience_language(active_user_notes)


def audience_language(notes: Sequence[LearnerNote]) -> str:
    """Resolve the audience language from active user-scope notes, or report it undetermined."""
    for note in notes:
        if note.kind == "preference" and note.concept_key.casefold() == LANGUAGE_NOTE_KEY:
            return note.observation
    return UNDETERMINED_LANGUAGE


def rank_notes(
    notes: Sequence[LearnerNote],
    *,
    current_concept_keys: frozenset[str],
) -> tuple[LearnerNote, ...]:
    normalized = frozenset(key.casefold() for key in current_concept_keys)

    def rank_key(note: LearnerNote) -> tuple[int, int, int, datetime]:
        return (
            int(note.concept_key.casefold() in normalized),
            int(note.kind in {"struggle", "misconception"}),
            int(note.kind == "preference"),
            note.last_observed_at,
        )

    # UUID is ascending as the last resort so reverse=True cannot choose among semantic ties.
    return tuple(sorted(sorted(notes, key=lambda note: note.id), key=rank_key, reverse=True))


def learner_note_view(note: LearnerNote) -> LearnerNoteView:
    return _view_from_state(_note_state(note))


async def _note_for_identity(
    session: AsyncSession,
    *,
    user_id: UUID,
    scope: MemoryScope,
    topic_id: UUID | None,
    concept_key: str,
    kind: MemoryKind,
) -> LearnerNote | None:
    statement = select(LearnerNote).where(
        LearnerNote.user_id == user_id,
        LearnerNote.scope == scope,
        LearnerNote.concept_key == concept_key,
        LearnerNote.kind == kind,
    )
    if scope == "user":
        statement = statement.where(LearnerNote.topic_id.is_(None))
    else:
        statement = statement.where(LearnerNote.topic_id == topic_id)
    return await session.scalar(statement.with_for_update())


def _scope_topic_id(study: Study, scope: MemoryScope) -> UUID | None:
    if scope == "user":
        return None
    if study.topic_id is None:
        raise ConflictError("topic-scoped memory requires a study in a topic")
    return study.topic_id


async def _enforce_topic_active_cap(
    session: AsyncSession,
    *,
    scope: MemoryScope,
    topic_id: UUID | None,
) -> None:
    if scope != "topic" or topic_id is None:
        return
    notes = await session.scalars(
        select(LearnerNote.id)
        .where(
            LearnerNote.topic_id == topic_id,
            LearnerNote.scope == "topic",
            LearnerNote.status == "active",
        )
        .with_for_update()
    )
    if len(tuple(notes)) >= TOPIC_ACTIVE_MEMORY_CAP:
        raise ConflictError("topic memory has reached its active-note cap")


async def _record_mutation(
    session: AsyncSession,
    *,
    study: Study,
    run_id: UUID,
    action: str,
    note: LearnerNote,
    before: LearnerNoteState | None,
    reason: str | None,
) -> MemoryMutationReceipt:
    event = RunEvent(
        study_id=study.id,
        event_seq=await next_event_seq(session, study.id),
        run_id=run_id,
        kind="memory.updated",
        payload={},
    )
    session.add(event)
    await session.flush()
    # LearnerNote timestamps use server defaults/onupdate and may be expired by
    # the flush; refresh before snapshotting to avoid async lazy loads.
    await session.refresh(note)
    after = _note_state(note)
    view = _view_from_state(after)
    event.payload = {
        "action": action,
        "undo_event_id": event.id,
        "undoable": True,
        "note": view.model_dump(mode="json"),
        "before": before.model_dump(mode="json") if before is not None else None,
        "after": after.model_dump(mode="json"),
        "reason": reason,
    }
    return MemoryMutationReceipt(
        action=cast(Literal["upsert", "resolve"], action),
        note=view,
        event_seq=event.event_seq,
        undo_event_id=event.id,
    )


def _note_state(note: LearnerNote) -> LearnerNoteState:
    return LearnerNoteState(
        id=note.id,
        user_id=note.user_id,
        scope=cast(MemoryScope, note.scope),
        topic_id=note.topic_id,
        concept_key=note.concept_key,
        kind=cast(MemoryKind, note.kind),
        observation=note.observation,
        basis=cast(MemoryBasis, note.basis),
        status=cast(MemoryStatus, note.status),
        evidence_refs=tuple(cast(list[dict[str, object]], note.evidence_refs)),
        last_observed_at=note.last_observed_at,
        created_at=note.created_at,
        updated_at=note.updated_at,
    )


def _view_from_state(state: LearnerNoteState) -> LearnerNoteView:
    return LearnerNoteView(
        id=state.id,
        scope=state.scope,
        concept_key=state.concept_key,
        kind=state.kind,
        observation=state.observation,
        basis=state.basis,
        status=state.status,
        last_observed_at=state.last_observed_at,
    )


def _event_state(payload: dict[str, object], key: str) -> LearnerNoteState | None:
    value = payload.get(key)
    if value is None:
        return None
    if not isinstance(value, dict):
        raise RuntimeError(f"memory event {key} state is invalid")
    return LearnerNoteState.model_validate(value)


def _restore_note(note: LearnerNote, state: LearnerNoteState) -> None:
    note.user_id = state.user_id
    note.scope = state.scope
    note.topic_id = state.topic_id
    note.concept_key = state.concept_key
    note.kind = state.kind
    note.observation = state.observation
    note.basis = state.basis
    note.status = state.status
    note.evidence_refs = list(state.evidence_refs)
    note.last_observed_at = state.last_observed_at
    note.created_at = state.created_at
    note.updated_at = state.updated_at
