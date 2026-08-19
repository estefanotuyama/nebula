from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Literal
from uuid import NAMESPACE_URL, UUID, uuid5

import logfire
from pydantic import TypeAdapter
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.agents.illustrator.schemas import IllustrationRequest
from app.canvas.models import IllustrationJob
from app.canvas.schemas import (
    Block,
    IllustrationBlock,
    JobCompletion,
    PatchCommand,
    ReplaceOperation,
)
from app.canvas.service import apply_patch
from app.core.exceptions import BadRequestError, ConflictError, NotFoundError
from app.core.wake_channel import StudyWakeChannel
from app.illustration.executor import IllustrationExecutor, IllustrationSuccess
from app.runs.tasks import RunControl

DEFAULT_ILLUSTRATION_RETRIES = 2

_FALLBACK_ADAPTER: TypeAdapter[Block] = TypeAdapter(Block)


@dataclass(frozen=True)
class _PreparedJob:
    study_id: UUID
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
        prepared = await self._start(job_id)
        if prepared is None or control.shutdown_requested.is_set():
            return
        with logfire.span("run illustration job", role="illustrator", job_id=str(job_id)):
            outcome = await self._executor.execute(
                prepared.request,
                namespace=prepared.block_id.hex,
                max_retries=self._max_retries,
            )
        if control.shutdown_requested.is_set():
            return
        await self._record_attempts(job_id, outcome.attempts)
        if isinstance(outcome, IllustrationSuccess):
            block: Block = IllustrationBlock(
                title=prepared.request.title,
                alt_text=prepared.request.alt_text,
                description=prepared.request.description,
                svg=outcome.svg,
            )
            await self._swap(job_id, prepared, block, outcome="succeeded")
        else:
            logfire.warn(
                "illustration degraded after retries",
                job_id=str(job_id),
                error=outcome.error,
            )
            await self._swap(job_id, prepared, prepared.fallback, outcome="degraded")

    async def interrupt_jobs(self, job_ids: set[UUID]) -> None:
        # Shutdown leaves rows running/queued on purpose: the startup sweep (§4.5) is the single owner
        # of job recovery and re-dispatches whatever is still a pending placeholder.
        if job_ids:
            logfire.info("illustration jobs left for startup recovery", count=len(job_ids))

    async def _start(self, job_id: UUID) -> _PreparedJob | None:
        async with self._session_factory() as session, session.begin():
            job = await session.get(IllustrationJob, job_id)
            if job is None or job.status not in {"queued", "running"}:
                return None
            job.status = "running"
            job.started_at = datetime.now(UTC)
            payload = job.request
            return _PreparedJob(
                study_id=job.study_id,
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
    ) -> None:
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
            except BadRequestError as exc:
                await self._swap_without_source_refs(job_id, command, exc.code)

    async def _swap_without_source_refs(
        self,
        job_id: UUID,
        command: PatchCommand,
        error_code: str,
    ) -> None:
        # A fallback block carries source_refs the composer chose, and nothing validates them until
        # this swap. Letting the error escape leaves the placeholder pending forever, and the startup
        # sweep re-dispatches any still-pending placeholder, so the job would be retried -- and paid
        # for -- on every restart. Resolving the block without the refs costs a citation, not a run.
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

    async def _fail_stale(self, job_id: UUID, error_code: str) -> None:
        async with self._session_factory() as session, session.begin():
            job = await session.get(IllustrationJob, job_id)
            if job is not None and job.status in {"queued", "running"}:
                job.status = "failed"
                job.error_code = error_code
                job.completed_at = datetime.now(UTC)
