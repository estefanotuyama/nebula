from dataclasses import dataclass
from typing import Protocol, cast
from uuid import UUID

import logfire
from pydantic_ai.messages import ModelMessagesTypeAdapter, ModelResponse
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.agents.compactor import (
    CompactionBlockRef,
    CompactionInput,
    StudyThreadSummary,
    compactor_agent,
)
from app.agents.models import ModelBinding, build_compactor_binding
from app.agents.prompting import prompt_json
from app.canvas.models import CanvasBlock
from app.core.config import Settings
from app.core.logfire import safe_exception_attributes
from app.core.wake_channel import StudyWakeChannel
from app.memory.service import audience_language, select_active_notes
from app.runs.models import Run, RunEvent
from app.runs.support import next_event_seq, study_compacted_payload
from app.studies.models import Study
from app.studies.projection import StudyMessage


class CompactorExecutor(Protocol):
    async def summarize(self, brief: CompactionInput, *, study_id: UUID) -> StudyThreadSummary: ...


class PydanticCompactorExecutor:
    def __init__(self, *, settings: Settings | None = None, binding: ModelBinding | None = None) -> None:
        if settings is None and binding is None:
            raise ValueError("settings or a model binding is required")
        self._settings = settings
        self._binding = binding

    async def summarize(self, brief: CompactionInput, *, study_id: UUID) -> StudyThreadSummary:
        binding = self._model_binding()
        result = await compactor_agent.run(
            prompt_json(brief),
            conversation_id=str(study_id),
            deps=None,
            model=binding.model,
            model_settings=binding.settings,
        )
        return result.output

    def _model_binding(self) -> ModelBinding:
        if self._binding is None:
            assert self._settings is not None
            self._binding = build_compactor_binding(self._settings)
        return self._binding


@dataclass(frozen=True)
class _FoldPlan:
    through_run_seq: int
    folded_run_seqs: tuple[int, ...]


class CompactionService:
    def __init__(
        self,
        *,
        session_factory: async_sessionmaker[AsyncSession],
        wake_channel: StudyWakeChannel,
        executor: CompactorExecutor,
        threshold: int,
    ) -> None:
        self._session_factory = session_factory
        self._wake_channel = wake_channel
        self._executor = executor
        self._threshold = threshold

    async def maybe_compact(self, study_id: UUID, *, triggering_run_id: UUID) -> bool:
        async with self._session_factory() as session:
            study = await session.get(Study, study_id)
            if study is None or study.deleted_at is not None:
                return False
            triggering_run = await session.get(Run, triggering_run_id)
            if (
                triggering_run is None
                or triggering_run.study_id != study_id
                or triggering_run.status != "completed"
                or triggering_run.run_seq <= (study.summary_through_run_seq or 0)
            ):
                return False
            max_input_tokens = _max_tutor_request_input_tokens(triggering_run.model_messages)
            if max_input_tokens is None:
                logfire.error(
                    "Tutor request usage unavailable for compaction",
                    study_id=str(study_id),
                    run_id=str(triggering_run_id),
                    role="tutor",
                    event="compaction_usage_missing",
                )
                return False
            if max_input_tokens < self._threshold:
                return False
            # No Tutor runs in this path, so language must come from durable user memory.
            language = audience_language(
                await select_active_notes(session, user_id=study.user_id, scope="user", topic_id=None)
            )
            prior_summary = _prior_summary(study.thread_summary)
            first_run_seq = (study.summary_through_run_seq or 0) + 1
            folded_run_seqs = tuple(
                await session.scalars(
                    select(Run.run_seq)
                    .where(
                        Run.study_id == study_id,
                        Run.run_seq >= first_run_seq,
                        Run.run_seq <= triggering_run.run_seq,
                        Run.status.in_(("completed", "cancelled", "failed")),
                    )
                    .order_by(Run.run_seq)
                )
            )
            expected_run_seqs = tuple(range(first_run_seq, triggering_run.run_seq + 1))
            if folded_run_seqs != expected_run_seqs:
                return False
            plan = _FoldPlan(
                through_run_seq=triggering_run.run_seq,
                folded_run_seqs=folded_run_seqs,
            )

        pending_error: Exception | None = None
        lifecycle_span = logfire.span(
            "study compaction",
            study_id=str(study_id),
            run_id=str(triggering_run_id),
            role="compactor",
        )
        with lifecycle_span as span:
            try:
                async with self._session_factory() as session:
                    brief = await self._build_brief(
                        session,
                        study_id=study_id,
                        language=language,
                        prior_summary=prior_summary,
                        folded_run_seqs=plan.folded_run_seqs,
                    )
                summary = await self._executor.summarize(brief, study_id=study_id)

                async with self._session_factory() as session, session.begin():
                    # A new run's projection build takes the same study lock and cannot read a torn state.
                    study = await session.scalar(select(Study).where(Study.id == study_id).with_for_update())
                    if study is None or study.deleted_at is not None:
                        span.set_attribute("outcome", "study_unavailable")
                        return False
                    if plan.through_run_seq <= (study.summary_through_run_seq or 0):
                        # A concurrent compaction already folded these turns; this one is a no-op.
                        span.set_attribute("outcome", "superseded")
                        return False
                    through_message_seq = await session.scalar(
                        select(func.coalesce(func.max(StudyMessage.seq), 0)).where(
                            StudyMessage.study_id == study_id,
                            StudyMessage.run_id.in_(
                                select(Run.id).where(
                                    Run.study_id == study_id,
                                    Run.run_seq.in_(plan.folded_run_seqs),
                                )
                            ),
                        )
                    )
                    study.thread_summary = summary.model_dump(mode="json")
                    study.summary_through_run_seq = plan.through_run_seq
                    session.add(
                        RunEvent(
                            study_id=study_id,
                            event_seq=await next_event_seq(session, study_id),
                            run_id=None,
                            kind="study.compacted",
                            payload=study_compacted_payload(
                                through_run_seq=plan.through_run_seq,
                                through_message_seq=cast(int, through_message_seq),
                                compacted_runs=len(plan.folded_run_seqs),
                            ),
                        )
                    )
                await self._wake_channel.poke(study_id)
                span.set_attribute("outcome", "compacted")
                return True
            except Exception as exc:
                span.set_attribute("outcome", "failed")
                span.set_attributes(dict(safe_exception_attributes(exc)))
                pending_error = exc
        assert pending_error is not None
        raise pending_error

    async def _build_brief(
        self,
        session: AsyncSession,
        *,
        study_id: UUID,
        language: str,
        prior_summary: StudyThreadSummary | None,
        folded_run_seqs: tuple[int, ...],
    ) -> CompactionInput:
        run_ids = select(Run.id).where(Run.study_id == study_id, Run.run_seq.in_(folded_run_seqs))
        messages = (
            await session.scalars(
                select(StudyMessage)
                .where(StudyMessage.study_id == study_id, StudyMessage.run_id.in_(run_ids))
                .order_by(StudyMessage.seq)
            )
        ).all()
        transcript = "\n".join(
            f"{'learner' if message.role == 'user' else 'tutor'}: {message.content}" for message in messages
        )
        blocks = (
            await session.execute(
                select(CanvasBlock.id, CanvasBlock.semantic_label)
                .where(CanvasBlock.study_id == study_id)
                .order_by(CanvasBlock.position)
            )
        ).all()
        return CompactionInput(
            language=language,
            prior_summary=prior_summary,
            folded_transcript=transcript,
            canvas_blocks=tuple(
                CompactionBlockRef(block_id=str(block_id), label=label) for block_id, label in blocks
            ),
        )


class FakeCompactorExecutor:
    async def summarize(self, brief: CompactionInput, *, study_id: UUID) -> StudyThreadSummary:
        prior = brief.prior_summary or StudyThreadSummary()
        return StudyThreadSummary(
            answered_questions=(*prior.answered_questions, "Condensed the earlier conversation."),
            seen_explanations=prior.seen_explanations,
            demonstrated_understanding=prior.demonstrated_understanding,
            misconceptions=prior.misconceptions,
            open_loops=prior.open_loops,
            relevant_block_ids=tuple(block.block_id for block in brief.canvas_blocks),
        )


def _prior_summary(payload: object) -> StudyThreadSummary | None:
    if payload is None:
        return None
    return StudyThreadSummary.model_validate(cast(dict[str, object], payload))


def _max_tutor_request_input_tokens(payload: object) -> int | None:
    messages = ModelMessagesTypeAdapter.validate_python(payload)
    input_tokens = tuple(
        message.usage.input_tokens
        for message in messages
        if isinstance(message, ModelResponse) and message.usage.input_tokens > 0
    )
    return max(input_tokens, default=None)
