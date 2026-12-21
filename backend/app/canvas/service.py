from collections.abc import Collection, Iterable
from datetime import UTC, datetime
from typing import Any, cast
from uuid import UUID, uuid4

import logfire
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.canvas.models import CanvasBlock, IllustrationJob
from app.canvas.models import PatchReceipt as PatchReceiptRow
from app.canvas.schemas import (
    AppendOperation,
    Block,
    CommittedBlock,
    IllustrationBlock,
    ImageBlock,
    InsertAfterOperation,
    PatchCommand,
    PatchResult,
    PlanBlock,
    QueueIllustrationResult,
    ReplaceOperation,
    SourceRef,
)
from app.core.exceptions import (
    BadRequestError,
    CancellationRequestedError,
    ConflictError,
    NotFoundError,
    QuickBlockLimitError,
    StaleCanvasVersionError,
)
from app.core.wake_channel import StudyWakeChannel
from app.runs.models import Run, RunEvent
from app.sources.models import Source, SourcePage
from app.studies.models import UNTITLED_STUDY_TITLE, Study

QUICK_BLOCK_TYPES = frozenset({"text", "callout", "formula", "code", "table", "quiz", "key_points"})
QUICK_BLOCK_LIMIT = 2
SEMANTIC_LABEL_LENGTH = 80
# Keep inspection bounded to the digest's individually described tail.
NEIGHBORHOOD_BLOCK_LIMIT = 10


class UnknownCanvasBlockError(ConflictError):
    code = "unknown_canvas_block"


class CanvasInspectorService:
    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self._session_factory = session_factory

    async def inspect(self, *, study_id: UUID, block_ids: tuple[UUID, ...]) -> tuple[CanvasBlock, ...]:
        if not block_ids:
            return ()
        async with self._session_factory() as session:
            blocks = tuple(
                (
                    await session.scalars(
                        select(CanvasBlock)
                        .where(CanvasBlock.study_id == study_id, CanvasBlock.id.in_(block_ids))
                        .order_by(CanvasBlock.position)
                    )
                ).all()
            )
        found_ids = {block.id for block in blocks}
        missing_ids = tuple(block_id for block_id in block_ids if block_id not in found_ids)
        if missing_ids:
            raise UnknownCanvasBlockError(
                "canvas blocks do not belong to the study",
                detail={"block_ids": [str(block_id) for block_id in missing_ids]},
            )
        return blocks

    async def revision_preview(
        self, *, study_id: UUID, block_ids: tuple[UUID, ...]
    ) -> tuple[CanvasBlock, ...]:
        selected = await self.inspect(study_id=study_id, block_ids=block_ids)
        if not selected or len(selected) >= NEIGHBORHOOD_BLOCK_LIMIT:
            return selected

        selected_positions = {block.position for block in selected}
        positions: list[int] = []
        for distance in range(1, NEIGHBORHOOD_BLOCK_LIMIT + 1):
            if distance == 1:
                positions.extend((selected[0].position - 1, selected[-1].position + 1))
            for block in selected:
                positions.extend((block.position - distance, block.position + distance))
        candidates = tuple(
            dict.fromkeys(
                position for position in positions if position >= 0 and position not in selected_positions
            )
        )
        async with self._session_factory() as session:
            rows = (
                await session.execute(
                    select(CanvasBlock.id, CanvasBlock.position).where(
                        CanvasBlock.study_id == study_id,
                        CanvasBlock.position.in_(candidates),
                    )
                )
            ).all()
        ids_by_position = {position: block_id for block_id, position in rows}
        neighbor_ids = tuple(
            ids_by_position[position] for position in candidates if position in ids_by_position
        )[: NEIGHBORHOOD_BLOCK_LIMIT - len(selected)]
        neighbors = await self.inspect(study_id=study_id, block_ids=neighbor_ids)
        return tuple(sorted((*selected, *neighbors), key=lambda block: block.position))

    async def neighborhood(self, *, study_id: UUID, anchor_ids: tuple[UUID, ...]) -> tuple[CanvasBlock, ...]:
        """Read the run of blocks ending at the anchors, or at the canvas tail when there are none."""
        landing = select(func.max(CanvasBlock.position)).where(CanvasBlock.study_id == study_id)
        if anchor_ids:
            landing = landing.where(CanvasBlock.id.in_(anchor_ids))
        async with self._session_factory() as session:
            blocks = (
                await session.scalars(
                    select(CanvasBlock)
                    .where(
                        CanvasBlock.study_id == study_id,
                        CanvasBlock.position <= landing.scalar_subquery(),
                    )
                    .order_by(CanvasBlock.position.desc())
                    .limit(NEIGHBORHOOD_BLOCK_LIMIT)
                )
            ).all()
        return tuple(reversed(blocks))


async def apply_patch(
    command: PatchCommand,
    *,
    session: AsyncSession,
    wake_channel: StudyWakeChannel,
) -> PatchResult:
    _validate_static_origin_rules(command)
    should_poke = False
    first_commit_run: Run | None = None

    async with session.begin():
        study = await session.scalar(select(Study).where(Study.id == command.study_id).with_for_update())
        if study is None:
            raise NotFoundError("Study", str(command.study_id))

        stored_row = await session.get(PatchReceiptRow, command.command_id)
        if stored_row is not None:
            if stored_row.study_id != command.study_id:
                raise ConflictError("command_id is already used by another study")
            result = PatchResult.model_validate(stored_row.receipt)
        else:
            run = await _load_run(session, command)
            _reject_cancelled_run(run)
            if run is not None and await _is_first_run_canvas_patch(session, run.id):
                first_commit_run = run
            await _validate_quick_block_cap(session, command)

            # A job swap guards on its block revision, not the canvas version: unrelated blocks
            # may have advanced the version while the placeholder waited, and that must not reject it.
            if command.origin != "job" and study.canvas_version != command.expected_canvas_version:
                raise StaleCanvasVersionError(
                    expected=command.expected_canvas_version,
                    actual=study.canvas_version,
                )

            blocks = list(
                (
                    await session.scalars(
                        select(CanvasBlock)
                        .where(CanvasBlock.study_id == study.id)
                        .order_by(CanvasBlock.position)
                    )
                ).all()
            )
            job = await _load_and_validate_job(session, command, blocks)
            job_operation = command.operations[0] if job is not None else None
            current = (
                next((block for block in blocks if block.id == job.block_id), None)
                if job is not None
                else None
            )
            retaining_prior_drawing = (
                job is not None
                and command.job_completion is not None
                and command.job_completion.outcome == "degraded"
                and isinstance(job_operation, ReplaceOperation)
                and isinstance(job_operation.block, IllustrationBlock)
                and current is not None
                and _block_payload(job_operation.block) == current.payload
                and _source_ref_payload(job_operation.block.source_refs) == current.source_refs
            )
            if not retaining_prior_drawing:
                await _validate_source_refs(
                    session,
                    study,
                    _source_refs(command),
                    _citable_pages(command),
                )
            committed, event_operations = _apply_operations(command, blocks)
            job_event = None
            if job is not None:
                job_event = _finalize_job(command, job, committed)
                # Rebuild the replace payload after the outcome status is set so the canvas.patch
                # event carries the real degraded/active status, not the interim active from _replace_row.
                event_operations = [{"op": "replace", "block": _event_block(committed[0])}]
            canvas_version = study.canvas_version + 1
            event_seq = await _next_event_seq(session, study.id)
            study.canvas_version = canvas_version

            result = PatchResult(
                command_id=command.command_id,
                study_id=study.id,
                canvas_version=canvas_version,
                event_seq=event_seq,
                blocks=tuple(_committed_block(block) for block in committed),
            )
            event_payload = {
                "command_id": str(command.command_id),
                "canvas_version": canvas_version,
                "origin": command.origin,
                "operations": event_operations,
            }
            rows: list[object] = [
                *committed,
                PatchReceiptRow(
                    command_id=command.command_id,
                    study_id=study.id,
                    receipt=result.model_dump(mode="json"),
                ),
                RunEvent(
                    study_id=study.id,
                    event_seq=event_seq,
                    run_id=command.run_id,
                    kind="canvas.patch",
                    payload=event_payload,
                ),
            ]
            if job_event is not None:
                # canvas.job shares the swap commit so restore and replay agree.
                rows.append(
                    RunEvent(
                        study_id=study.id,
                        event_seq=event_seq + 1,
                        run_id=command.run_id,
                        kind="canvas.job",
                        payload=job_event,
                    )
                )
            heading = next((block for block in committed if block.type == "heading"), None)
            if study.title == UNTITLED_STUDY_TITLE and heading is not None:
                # The learner already sees the lesson's name on the canvas while the run continues.
                study.title = str(heading.payload["text"])
                rows.append(
                    RunEvent(
                        study_id=study.id,
                        event_seq=event_seq + 1,
                        run_id=command.run_id,
                        kind="study.updated",
                        payload={"title": study.title},
                    )
                )
            session.add_all(rows)
            should_poke = True

    if should_poke:
        if first_commit_run is not None:
            _record_first_block_latency(
                first_commit_run,
                study_id=command.study_id,
                role={
                    "composer": "composer",
                    "tutor_quick": "tutor",
                    "plan_projection": "planner",
                }.get(command.origin, "application"),
            )
        await wake_channel.poke(command.study_id)
    return result


async def queue_illustration(
    *,
    command_id: UUID,
    study_id: UUID,
    run_id: UUID | None,
    expected_canvas_version: int,
    placeholder: IllustrationBlock,
    fallback_source_refs: tuple[SourceRef, ...],
    request: dict[str, Any],
    target_block_id: UUID | None = None,
    expected_block_revision: int | None = None,
    citable_pages: tuple[SourceRef, ...] | None = None,
    session: AsyncSession,
    wake_channel: StudyWakeChannel,
) -> QueueIllustrationResult:
    """Queue a new drawing or a same-id revision in one canvas transaction."""
    if placeholder.svg is not None:
        raise BadRequestError("an illustration placeholder must not carry svg markup")
    should_poke = False
    first_commit_run: Run | None = None
    async with session.begin():
        study = await session.scalar(select(Study).where(Study.id == study_id).with_for_update())
        if study is None:
            raise NotFoundError("Study", str(study_id))
        stored_row = await session.get(PatchReceiptRow, command_id)
        if stored_row is not None:
            if stored_row.study_id != study_id:
                raise ConflictError("command_id is already used by another study")
            result = QueueIllustrationResult.model_validate(stored_row.receipt)
        else:
            run = None
            if run_id is not None:
                run = await session.scalar(select(Run).where(Run.id == run_id, Run.study_id == study_id))
                if run is None:
                    raise NotFoundError("Run", str(run_id))
                _reject_cancelled_run(run)
                if await _is_first_run_canvas_patch(session, run.id):
                    first_commit_run = run
            if study.canvas_version != expected_canvas_version:
                raise StaleCanvasVersionError(
                    expected=expected_canvas_version,
                    actual=study.canvas_version,
                )
            citable_page_set = (
                {(ref.source_id, ref.page_number) for ref in citable_pages}
                if citable_pages is not None
                else None
            )
            await _validate_source_refs(
                session,
                study,
                {(ref.source_id, ref.page_number) for ref in placeholder.source_refs},
                citable_page_set,
            )
            if citable_page_set is not None and target_block_id is None:
                missing = {
                    (ref.source_id, ref.page_number) for ref in fallback_source_refs
                } - citable_page_set
                if missing:
                    raise BadRequestError(
                        "source reference is not among the pages this composition was given",
                        detail={"source_refs": _rejected_source_refs(missing)},
                    )
            if target_block_id is None:
                position = cast(
                    int,
                    await session.scalar(
                        select(func.count()).select_from(CanvasBlock).where(CanvasBlock.study_id == study_id)
                    ),
                )
                block = CanvasBlock(
                    id=uuid4(),
                    study_id=study_id,
                    position=position,
                    type="illustration",
                    revision=1,
                    status="pending",
                    semantic_label=_semantic_label(placeholder),
                    payload=_block_payload(placeholder),
                    source_refs=_source_ref_payload(placeholder.source_refs),
                    created_by_run_id=run_id,
                )
                fallback = request["fallback"]
                event_operation = {"op": "append", "blocks": [_event_block(block)]}
            else:
                block = await session.get(CanvasBlock, target_block_id)
                if block is None or block.study_id != study_id:
                    raise ConflictError("illustration target does not belong to the study")
                if expected_block_revision is None:
                    raise BadRequestError("illustration revision requires expected_block_revision")
                _require_revision(block, expected_block_revision)
                if (
                    block.type != "illustration"
                    or block.status not in {"active", "degraded"}
                    or not isinstance(block.payload.get("svg"), str)
                ):
                    raise ConflictError("illustration target is not a completed drawing")
                fallback = {
                    "type": "illustration",
                    **block.payload,
                    "source_refs": block.source_refs or [],
                }
                block.revision += 1
                block.status = "pending"
                block.degraded_from = None
                event_operation = {"op": "replace", "block": _event_block(block)}
            illustration_request = dict(request["request"])
            illustration_request["existing_svg"] = block.payload.get("svg") if target_block_id else None
            job_request = {"request": illustration_request, "fallback": fallback}
            job = IllustrationJob(
                id=uuid4(),
                study_id=study_id,
                block_id=block.id,
                expected_block_revision=block.revision,
                status="queued",
                request=job_request,
                attempts=0,
            )
            canvas_version = study.canvas_version + 1
            event_seq = await _next_event_seq(session, study_id)
            study.canvas_version = canvas_version
            result = QueueIllustrationResult(
                command_id=command_id,
                study_id=study_id,
                job_id=job.id,
                block_id=block.id,
                block_revision=block.revision,
                canvas_version=canvas_version,
                event_seq=event_seq,
            )
            event_payload = {
                "command_id": str(command_id),
                "canvas_version": canvas_version,
                "origin": "composer",
                "operations": [event_operation],
            }
            session.add(block)
            await session.flush()
            session.add_all(
                [
                    job,
                    PatchReceiptRow(
                        command_id=command_id,
                        study_id=study_id,
                        receipt=result.model_dump(mode="json"),
                    ),
                    RunEvent(
                        study_id=study_id,
                        event_seq=event_seq,
                        run_id=run_id,
                        kind="canvas.patch",
                        payload=event_payload,
                    ),
                ]
            )
            should_poke = True

    if should_poke:
        if first_commit_run is not None:
            _record_first_block_latency(first_commit_run, study_id=study_id, role="composer")
        await wake_channel.poke(study_id)
    return result


async def _is_first_run_canvas_patch(session: AsyncSession, run_id: UUID) -> bool:
    prior_patch = await session.scalar(
        select(RunEvent.id).where(RunEvent.run_id == run_id, RunEvent.kind == "canvas.patch").limit(1)
    )
    return prior_patch is None


def _record_first_block_latency(run: Run, *, study_id: UUID, role: str) -> None:
    latency_seconds = max(0.0, (datetime.now(UTC) - run.created_at).total_seconds())
    logfire.info(
        "First canvas block committed",
        latency_seconds=latency_seconds,
        study_id=str(study_id),
        run_id=str(run.id),
        role=role,
        trigger=run.trigger,
    )


# apply_patch rejects cancel_requested runs and _replace_row always writes status=active.
async def fail_stranded_drafting_plans(
    session: AsyncSession,
    *,
    run_ids: Collection[UUID],
    event_counters: dict[UUID, int],
) -> None:
    if not run_ids:
        return
    blocks = tuple(
        (
            await session.scalars(
                select(CanvasBlock)
                .where(
                    CanvasBlock.created_by_run_id.in_(tuple(run_ids)),
                    CanvasBlock.type == "plan",
                    CanvasBlock.status != "failed",
                    CanvasBlock.payload["status"].astext == "drafting",
                )
                .order_by(CanvasBlock.study_id, CanvasBlock.position)
            )
        ).all()
    )
    if not blocks:
        return
    studies = {
        study.id: study
        for study in (
            await session.scalars(select(Study).where(Study.id.in_({block.study_id for block in blocks})))
        ).all()
    }
    blocks_by_run: dict[UUID, list[CanvasBlock]] = {}
    for block in blocks:
        run_id = block.created_by_run_id
        if run_id is None:
            continue
        block.revision += 1
        block.status = "failed"
        blocks_by_run.setdefault(run_id, []).append(block)
    for run_id, run_blocks in blocks_by_run.items():
        study = studies[run_blocks[0].study_id]
        study.canvas_version += 1
        event_counters[study.id] += 1
        session.add(
            RunEvent(
                study_id=study.id,
                event_seq=event_counters[study.id],
                run_id=run_id,
                kind="canvas.patch",
                payload={
                    "command_id": str(uuid4()),
                    "canvas_version": study.canvas_version,
                    "origin": "plan_projection",
                    "operations": [{"op": "replace", "block": _event_block(block)} for block in run_blocks],
                },
            )
        )


async def _load_and_validate_job(
    session: AsyncSession,
    command: PatchCommand,
    blocks: list[CanvasBlock],
) -> IllustrationJob | None:
    if command.origin != "job":
        return None
    assert command.job_completion is not None
    operation = command.operations[0]
    assert isinstance(operation, ReplaceOperation)
    job = await session.get(IllustrationJob, command.job_completion.job_id)
    if job is None:
        raise NotFoundError("Illustration job", str(command.job_completion.job_id))
    if job.study_id != command.study_id or job.block_id != operation.block_id:
        raise ConflictError("job does not target this study block")
    if job.status not in {"queued", "running"}:
        raise ConflictError("illustration job is already terminal")
    if job.expected_block_revision != operation.expected_revision:
        raise ConflictError(
            "expected_block_revision is stale",
            detail={"expected": operation.expected_revision, "actual": job.expected_block_revision},
        )
    target = next((block for block in blocks if block.id == operation.block_id), None)
    if target is None:
        raise NotFoundError("Canvas block", str(operation.block_id))
    if target.type != "illustration" or target.status != "pending":
        raise ConflictError("illustration job target is no longer a pending placeholder")
    return job


def _finalize_job(
    command: PatchCommand,
    job: IllustrationJob,
    committed: list[CanvasBlock],
) -> dict[str, object]:
    assert command.job_completion is not None
    block = committed[0]
    succeeded = command.job_completion.outcome == "succeeded"
    block.status = "active" if succeeded else "degraded"
    block.degraded_from = None if succeeded else "illustration"
    job.status = "succeeded" if succeeded else "failed"
    job.completed_at = datetime.now(UTC)
    return {
        "job_id": str(job.id),
        "block_id": str(block.id),
        "status": block.status,
        "degraded_from": block.degraded_from,
    }


def _validate_static_origin_rules(command: PatchCommand) -> None:
    for block in _draft_blocks(command):
        # No path routes an ingested source asset into a brief, so every url an image block can carry
        # is one a model invented, and the canvas renders it into <img src> with no CSP behind it --
        # the same fetch channel the chat markdown renderer and the SVG sanitizer both close. Making
        # the block reachable means building the supplying path first: assets carried on the brief's
        # grounding pages, an asset id the Composer cites, and the service resolving that id to the
        # stored path, so the url is never a model's to write.
        if isinstance(block, ImageBlock):
            raise BadRequestError("image blocks require a supplied source asset, which no brief carries")
        # Guarding svg alone left the empty half open: an illustration committed outside the swap goes
        # in active with no drawing and renders "Illustration unavailable" permanently, with none of
        # the pre-authored fallback that queue_illustration makes mandatory.
        if isinstance(block, IllustrationBlock) and command.origin != "job":
            raise BadRequestError("illustration blocks may only be committed by the sanitized job swap")
        # A plan block carries the plan_id and version the Accept button posts, so an authored one is
        # a consent surface: the learner would accept the items they read while the service adopts
        # the stored snapshot those ids actually name.
        if isinstance(block, PlanBlock) and command.origin != "plan_projection":
            raise BadRequestError("plan blocks may only be committed by the plan projection")
    if command.origin != "tutor_quick":
        return
    if command.run_id is None:
        raise BadRequestError("tutor_quick patches require a run_id")

    invalid_types = sorted({block.type for block in _draft_blocks(command)} - QUICK_BLOCK_TYPES)
    if invalid_types:
        raise BadRequestError(
            "tutor_quick patch contains a non-whitelisted block type",
            detail={"block_types": invalid_types},
        )


async def _load_run(session: AsyncSession, command: PatchCommand) -> Run | None:
    if command.run_id is None:
        return None
    run = await session.scalar(select(Run).where(Run.id == command.run_id, Run.study_id == command.study_id))
    if run is None:
        raise NotFoundError("Run", str(command.run_id))
    return run


def _reject_cancelled_run(run: Run | None) -> None:
    if run is not None and run.status == "cancel_requested":
        raise CancellationRequestedError("run cancellation was requested")


async def _validate_quick_block_cap(session: AsyncSession, command: PatchCommand) -> None:
    if command.origin != "tutor_quick" or command.run_id is None:
        return
    payloads = (
        await session.scalars(
            select(RunEvent.payload).where(
                RunEvent.run_id == command.run_id,
                RunEvent.kind == "canvas.patch",
            )
        )
    ).all()
    prior_count = sum(
        _event_block_count(payload) for payload in payloads if payload.get("origin") == "tutor_quick"
    )
    if prior_count + len(tuple(_draft_blocks(command))) > QUICK_BLOCK_LIMIT:
        # Its own code, not a bare conflict: quick_block reads it to answer with the one recovery
        # this wall has, and a stale canvas version must not be mistaken for it.
        raise QuickBlockLimitError(f"a run may commit at most {QUICK_BLOCK_LIMIT} quick blocks")


def _event_block_count(payload: dict[str, Any]) -> int:
    count = 0
    operations = payload.get("operations")
    if not isinstance(operations, list):
        return count
    for operation in operations:
        if not isinstance(operation, dict):
            continue
        if operation.get("op") == "replace":
            count += 1
        else:
            blocks = operation.get("blocks")
            if isinstance(blocks, list):
                count += len(blocks)
    return count


def _citable_pages(command: PatchCommand) -> set[tuple[UUID, int]] | None:
    if command.citable_pages is None:
        return None
    return {(ref.source_id, ref.page_number) for ref in command.citable_pages}


def _rejected_source_refs(refs: set[tuple[UUID, int]]) -> list[dict[str, object]]:
    return [
        {"source_id": str(source_id), "page_number": page_number}
        for source_id, page_number in sorted(refs, key=lambda ref: (str(ref[0]), ref[1]))
    ]


async def _validate_source_refs(
    session: AsyncSession,
    study: Study,
    refs: set[tuple[UUID, int]],
    citable_pages: set[tuple[UUID, int]] | None,
) -> None:
    if not refs:
        return
    # A truncated pack can omit a page that still exists on the Study. Decision 7 cites
    # the grounding pages; existence-on-Study is not enough.
    if citable_pages is not None:
        missing = refs - citable_pages
        if missing:
            raise BadRequestError(
                "source reference is not among the pages this composition was given",
                detail={"source_refs": _rejected_source_refs(missing)},
            )
    source_ids = {source_id for source_id, _ in refs}
    query = (
        select(SourcePage.source_id, SourcePage.number, Source.study_id, Source.topic_id)
        .join(Source, Source.id == SourcePage.source_id)
        .where(SourcePage.source_id.in_(source_ids))
    )
    rows = (await session.execute(query)).all()
    found = {
        (source_id, page_number)
        for source_id, page_number, source_study_id, source_topic_id in rows
        if source_study_id == study.id or (study.topic_id is not None and source_topic_id == study.topic_id)
    }
    missing = refs - found
    if missing:
        raise BadRequestError(
            "source reference does not resolve within the study",
            detail={"source_refs": _rejected_source_refs(missing)},
        )


def _source_refs(command: PatchCommand) -> set[tuple[UUID, int]]:
    return {(ref.source_id, ref.page_number) for block in _draft_blocks(command) for ref in block.source_refs}


def _draft_blocks(command: PatchCommand) -> Iterable[Block]:
    for operation in command.operations:
        if isinstance(operation, ReplaceOperation):
            yield operation.block
        else:
            yield from operation.blocks


def _apply_operations(
    command: PatchCommand,
    blocks: list[CanvasBlock],
) -> tuple[list[CanvasBlock], list[dict[str, object]]]:
    committed: list[CanvasBlock] = []
    event_operations: list[dict[str, object]] = []
    by_id = {block.id: block for block in blocks}

    for operation in command.operations:
        if isinstance(operation, AppendOperation):
            new_blocks = _new_rows(command, operation.blocks, start=len(blocks))
            blocks.extend(new_blocks)
            by_id.update((block.id, block) for block in new_blocks)
            committed.extend(new_blocks)
            event_operations.append({"op": "append", "blocks": [_event_block(block) for block in new_blocks]})
        elif isinstance(operation, InsertAfterOperation):
            anchor = _target_block(by_id, operation.block_id)
            _require_revision(anchor, operation.expected_revision)
            insertion_index = blocks.index(anchor) + 1
            for later in blocks[insertion_index:]:
                later.position += len(operation.blocks)
            new_blocks = _new_rows(command, operation.blocks, start=insertion_index)
            blocks[insertion_index:insertion_index] = new_blocks
            by_id.update((block.id, block) for block in new_blocks)
            committed.extend(new_blocks)
            event_operations.append(
                {
                    "op": "insert_after",
                    "block_id": str(anchor.id),
                    "blocks": [_event_block(block) for block in new_blocks],
                }
            )
        else:
            target = _target_block(by_id, operation.block_id)
            _require_revision(target, operation.expected_revision)
            _replace_row(target, operation.block)
            committed.append(target)
            event_operations.append({"op": "replace", "block": _event_block(target)})

    return committed, event_operations


def _new_rows(
    command: PatchCommand,
    drafts: tuple[Block, ...],
    *,
    start: int,
) -> list[CanvasBlock]:
    return [
        CanvasBlock(
            id=uuid4(),
            study_id=command.study_id,
            position=start + offset,
            type=draft.type,
            revision=1,
            status="active",
            semantic_label=_semantic_label(draft),
            payload=_block_payload(draft),
            source_refs=_source_ref_payload(draft.source_refs),
            created_by_run_id=command.run_id,
        )
        for offset, draft in enumerate(drafts)
    ]


def _replace_row(row: CanvasBlock, draft: Block) -> None:
    if row.type == "plan" and draft.type != "plan":
        raise BadRequestError("cannot change a plan block into another type")
    row.type = draft.type
    row.revision += 1
    row.status = "active"
    row.semantic_label = _semantic_label(draft)
    row.payload = _block_payload(draft)
    row.source_refs = _source_ref_payload(draft.source_refs)
    row.degraded_from = None


def _target_block(by_id: dict[UUID, CanvasBlock], block_id: UUID) -> CanvasBlock:
    block = by_id.get(block_id)
    if block is None:
        raise NotFoundError("Canvas block", str(block_id))
    return block


def _require_revision(block: CanvasBlock, expected_revision: int) -> None:
    if block.revision != expected_revision:
        raise ConflictError(
            "expected_revision is stale",
            detail={
                "block_id": str(block.id),
                "expected": expected_revision,
                "actual": block.revision,
            },
        )


async def _next_event_seq(session: AsyncSession, study_id: UUID) -> int:
    current = await session.scalar(
        select(func.coalesce(func.max(RunEvent.event_seq), 0)).where(RunEvent.study_id == study_id)
    )
    return cast(int, current) + 1


def _block_payload(block: Block) -> dict[str, object]:
    return block.model_dump(mode="json", exclude={"type", "source_refs"})


def _source_ref_payload(refs: tuple[SourceRef, ...]) -> list[dict[str, object]] | None:
    if not refs:
        return None
    return [ref.model_dump(mode="json") for ref in refs]


def _semantic_label(block: Block) -> str:
    payload = block.model_dump(mode="python")
    for field in ("title", "question", "text", "content", "latex", "description", "problem"):
        value = payload.get(field)
        if isinstance(value, str) and value.strip():
            return " ".join(value.split())[:SEMANTIC_LABEL_LENGTH]
    if block.type == "key_points":
        items = payload.get("items")
        if isinstance(items, tuple) and items:
            first_item = items[0]
            if isinstance(first_item, dict):
                text = first_item.get("text")
                if isinstance(text, str):
                    return " ".join(text.split())[:SEMANTIC_LABEL_LENGTH]
    if block.type == "code":
        code = payload.get("code")
        if isinstance(code, str):
            return next(line for line in code.splitlines() if line.strip())[:SEMANTIC_LABEL_LENGTH]
    return block.type.replace("_", " ").title()


def _committed_block(block: CanvasBlock) -> CommittedBlock:
    refs = tuple(SourceRef.model_validate(ref) for ref in block.source_refs or [])
    return CommittedBlock(
        id=block.id,
        position=block.position,
        type=block.type,
        revision=block.revision,
        status=block.status,
        semantic_label=block.semantic_label,
        payload=block.payload,
        source_refs=refs,
    )


def _event_block(block: CanvasBlock) -> dict[str, object]:
    return _committed_block(block).model_dump(mode="json")
