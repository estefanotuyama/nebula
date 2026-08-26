from dataclasses import dataclass
from typing import Protocol, cast
from uuid import UUID

import logfire
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.agents.compactor import (
    CompactionBlockRef,
    CompactionInput,
    StudyThreadSummary,
    compactor_agent,
)
from app.agents.models import ModelBinding, build_compactor_binding
from app.canvas.models import CanvasBlock
from app.core.config import Settings
from app.core.wake_channel import StudyWakeChannel
from app.memory.service import audience_language, select_active_notes
from app.runs.models import Run, RunEvent
from app.runs.support import next_event_seq, study_compacted_payload
from app.studies.models import Study
from app.studies.projection import RECENT_TURN_TOKEN_BUDGET, StudyMessage, recent_tail_run_tokens


class CompactorExecutor(Protocol):
    async def summarize(self, brief: CompactionInput) -> StudyThreadSummary: ...


class PydanticCompactorExecutor:
    def __init__(self, *, settings: Settings | None = None, binding: ModelBinding | None = None) -> None:
        if settings is None and binding is None:
            raise ValueError("settings or a model binding is required")
        self._settings = settings
        self._binding = binding

    async def summarize(self, brief: CompactionInput) -> StudyThreadSummary:
        binding = self._model_binding()
        with logfire.span("compact study thread", role="compactor"):
            result = await compactor_agent.run(
                brief.model_dump_json(),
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

    async def maybe_compact(self, study_id: UUID) -> bool:
        async with self._session_factory() as session:
            study = await session.get(Study, study_id)
            if study is None or study.deleted_at is not None:
                return False
            # No Tutor runs in this path, so the language cannot ride a brief field a model fills:
            # it has to be durable state, which §3 places in user memory.
            language = audience_language(
                await select_active_notes(session, user_id=study.user_id, scope="user", topic_id=None)
            )
            prior_summary = _prior_summary(study.thread_summary)
            tail = await recent_tail_run_tokens(
                session,
                study_id=study_id,
                summary_through_run_seq=study.summary_through_run_seq,
            )
        plan = _plan_fold(tail, self._threshold)
        if plan is None:
            return False

        async with self._session_factory() as session:
            brief = await self._build_brief(
                session,
                study_id=study_id,
                language=language,
                prior_summary=prior_summary,
                folded_run_seqs=plan.folded_run_seqs,
            )
        summary = await self._executor.summarize(brief)

        changed = False
        async with self._session_factory() as session, session.begin():
            # The study row lock is the serialization point: a new run's projection build takes the
            # same lock, so it cannot read a torn state mid-write (§4.5).
            study = await session.scalar(select(Study).where(Study.id == study_id).with_for_update())
            if study is None or study.deleted_at is not None:
                return False
            if plan.through_run_seq <= (study.summary_through_run_seq or 0):
                # A concurrent compaction already folded these turns; this one is a no-op.
                return False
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
                        compacted_runs=len(plan.folded_run_seqs),
                    ),
                )
            )
            changed = True
        if changed:
            await self._wake_channel.poke(study_id)
        return changed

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
    async def summarize(self, brief: CompactionInput) -> StudyThreadSummary:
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


def _plan_fold(tail: tuple[tuple[int, int], ...], threshold: int) -> _FoldPlan | None:
    total = sum(tokens for _, tokens in tail)
    if len(tail) < 2 or total <= threshold:
        return None
    # The threshold decides *when* to pay for a compaction; the window decides *how much* is worth
    # keeping verbatim. Folding down to the threshold left every run between the window and the
    # threshold covered by nothing: the summary stops at the last folded run, and build_recent_turns
    # stops at RECENT_TURN_TOKEN_BUDGET. Measured at the shipped 20k/6k, that orphaned six runs and
    # 15k tokens -- turns the learner had, that the Tutor can neither read nor recall.
    #
    # Whole runs are the fold unit, so tool-call/result pairs (contained in a run) are never split.
    keep_budget = min(threshold, RECENT_TURN_TOKEN_BUDGET)
    keep_from = len(tail) - 1
    kept = tail[-1][1]
    for index in range(len(tail) - 2, -1, -1):
        if kept + tail[index][1] > keep_budget:
            break
        kept += tail[index][1]
        keep_from = index
    folded = tail[:keep_from]
    if not folded:
        return None
    return _FoldPlan(
        through_run_seq=folded[-1][0],
        folded_run_seqs=tuple(seq for seq, _ in folded),
    )
