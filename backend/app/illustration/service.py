from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Literal
from uuid import NAMESPACE_URL, UUID, uuid5

import logfire
from pydantic import TypeAdapter
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.agents.illustrator.schemas import IllustrationRequest
from app.canvas.models import CanvasBlock, IllustrationJob
from app.canvas.schemas import (
    Block,
    IllustrationBlock,
    JobCompletion,
    PatchCommand,
    ReplaceOperation,
)
from app.canvas.service import apply_patch
from app.core.exceptions import BadRequestError, ConflictError, NotFoundError
from app.core.logfire import safe_exception_attributes
from app.core.wake_channel import StudyWakeChannel
from app.illustration.executor import IllustrationExecutor, IllustrationSuccess
from app.runs.tasks import RunControl

DEFAULT_ILLUSTRATION_RETRIES = 2

_FALLBACK_ADAPTER: TypeAdapter[Block] = TypeAdapter(Block)


@dataclass(frozen=True)
class _PreparedJob:
    study_id: UUID
    run_id: UUID | None
    block_id: UUID
    expected_revision: int
    request: IllustrationRequest
    fallback: Block


class IllustrationJobService:
    def __init__(
        self,
        *,
        session_factory: async_sessionmaker[AsyncSession],
        wake_channel: StudyWakeChannel,
        executor: IllustrationExecutor,
        max_retries: int = DEFAULT_ILLUSTRATION_RETRIES,
    ) -> None:
        self._session_factory = session_factory
        self._wake_channel = wake_channel
        self._executor = executor
        self._max_retries = max_retries

    async def run_job(self, job_id: UUID, control: RunControl) -> None:
        pending_error: Exception | None = None
        with logfire.span(
            "illustration job",
            job_id=str(job_id),
            role="illustrator",
        ) as span:
            try:
                prepared = await self._start(job_id)
                if prepared is None:
                    span.set_attribute("outcome", "not_started")
                    return
                span.set_attribute("study_id", str(prepared.study_id))
                if prepared.run_id is not None:
                    span.set_attribute("run_id", str(prepared.run_id))
                if control.shutdown_requested.is_set():
                    span.set_attribute("outcome", "interrupted")
                    return
                try:
                    outcome = await self._executor.execute(
                        prepared.request,
                        study_id=prepared.study_id,
                        namespace=prepared.block_id.hex,
                        max_retries=self._max_retries,
                    )
                except Exception as exc:
                    if (
                        not isinstance(prepared.fallback, IllustrationBlock)
                        or control.shutdown_requested.is_set()
                    ):
                        raise
                    logfire.warn(
                        "illustration revision failed; retaining previous drawing",
                        job_id=str(job_id),
                        **safe_exception_attributes(exc),
                    )
                    final_outcome = await self._swap(job_id, prepared, prepared.fallback, outcome="degraded")
                    span.set_attribute("outcome", final_outcome)
                    return
                if control.shutdown_requested.is_set():
                    span.set_attribute("outcome", "interrupted")
                    return
                await self._record_attempts(job_id, outcome.attempts)
                if isinstance(outcome, IllustrationSuccess):
                    block: Block = IllustrationBlock(
                        title=prepared.request.title,
                        alt_text=prepared.request.alt_text,
                        description=prepared.request.description,
                        svg=outcome.svg,
                        source_refs=prepared.request.source_refs,
                    )
                    final_outcome = await self._swap(
                        job_id,
                        prepared,
                        block,
                        outcome="succeeded",
                    )
                    span.set_attribute("outcome", final_outcome)
                else:
                    logfire.warn(
                        "illustration degraded after retries",
                        job_id=str(job_id),
                        error_type="sanitization_failed",
                    )
                    final_outcome = await self._swap(
                        job_id,
                        prepared,
                        prepared.fallback,
                        outcome="degraded",
                    )
                    span.set_attribute("outcome", final_outcome)
            except Exception as exc:
                span.set_attribute("outcome", "failed")
                span.set_attributes(dict(safe_exception_attributes(exc)))
                pending_error = exc
        if pending_error is not None:
            raise pending_error

    async def interrupt_jobs(self, job_ids: set[UUID]) -> None:
        # Shutdown leaves rows running/queued on purpose: the startup sweep is the single owner
        # of job recovery and re-dispatches whatever is still a pending placeholder.
        if job_ids:
            logfire.info("illustration jobs left for startup recovery", count=len(job_ids))

    async def _start(self, job_id: UUID) -> _PreparedJob | None:
        async with self._session_factory() as session, session.begin():
            job = await session.get(IllustrationJob, job_id)
            if job is None or job.status not in {"queued", "running"}:
                return None
            block = await session.get(CanvasBlock, job.block_id)
            job.status = "running"
            job.started_at = datetime.now(UTC)
            payload = job.request
            return _PreparedJob(
                study_id=job.study_id,
                run_id=block.created_by_run_id if block is not None else None,
                block_id=job.block_id,
                expected_revision=job.expected_block_revision,
                request=IllustrationRequest.model_validate(payload["request"]),
                fallback=_FALLBACK_ADAPTER.validate_python(payload["fallback"]),
            )

    async def _record_attempts(self, job_id: UUID, attempts: int) -> None:
        async with self._session_factory() as session, session.begin():
            job = await session.get(IllustrationJob, job_id)
            if job is not None:
                job.attempts = attempts

    async def _swap(
        self,
        job_id: UUID,
        prepared: _PreparedJob,
        block: Block,
        *,
        outcome: Literal["succeeded", "degraded"],
    ) -> Literal["succeeded", "degraded", "failed"]:
        command = PatchCommand(
            command_id=uuid5(NAMESPACE_URL, f"nebula:illustration-swap:{job_id}"),
            study_id=prepared.study_id,
            run_id=None,
            origin="job",
            expected_canvas_version=0,
            operations=(
                ReplaceOperation(
                    block_id=prepared.block_id,
                    expected_revision=prepared.expected_revision,
                    block=block,
                ),
            ),
            job_completion=JobCompletion(job_id=job_id, outcome=outcome),
        )
        async with self._session_factory() as session:
            try:
                await apply_patch(command, session=session, wake_channel=self._wake_channel)
            except (ConflictError, NotFoundError) as exc:
                await self._fail_stale(job_id, exc.code)
                return "failed"
            except BadRequestError as exc:
                if not await self._swap_without_source_refs(job_id, command, exc.code):
                    return "failed"
        return outcome

    async def _swap_without_source_refs(
        self,
        job_id: UUID,
        command: PatchCommand,
        error_code: str,
    ) -> bool:
        # Legacy jobs and ungrounded queue calls can still reach this swap with unresolvable refs.
        # Letting the error escape leaves the placeholder pending forever, and the startup sweep
        # re-dispatches it on every restart. Resolving without the refs costs a citation, not a run.
        operation = command.operations[0]
        assert isinstance(operation, ReplaceOperation)
        retry = command.model_copy(
            update={
                "operations": (
                    operation.model_copy(
                        update={"block": operation.block.model_copy(update={"source_refs": ()})}
                    ),
                )
            }
        )
        logfire.warn(
            "illustration fallback dropped unresolvable source refs",
            job_id=str(job_id),
            error_code=error_code,
        )
        async with self._session_factory() as session:
            try:
                await apply_patch(retry, session=session, wake_channel=self._wake_channel)
            except (ConflictError, NotFoundError, BadRequestError) as exc:
                await self._fail_stale(job_id, exc.code)
                return False
        return True

    async def _fail_stale(self, job_id: UUID, error_code: str) -> None:
        async with self._session_factory() as session, session.begin():
            job = await session.get(IllustrationJob, job_id)
            if job is not None and job.status in {"queued", "running"}:
                job.status = "failed"
                job.error_code = error_code
                job.completed_at = datetime.now(UTC)
