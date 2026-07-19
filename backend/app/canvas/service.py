from collections.abc import Iterable
from typing import Any, cast
from uuid import UUID, uuid4

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.canvas.models import CanvasBlock
from app.canvas.models import PatchReceipt as PatchReceiptRow
from app.canvas.schemas import (
    AppendOperation,
    Block,
    CommittedBlock,
    InsertAfterOperation,
    PatchCommand,
    PatchResult,
    ReplaceOperation,
    SourceRef,
)
from app.core.exceptions import (
    BadRequestError,
    CancellationRequestedError,
    ConflictError,
    NotFoundError,
)
from app.core.wake_channel import StudyWakeChannel
from app.runs.models import Run, RunEvent
from app.sources.models import Source, SourcePage
from app.studies.models import Study

QUICK_BLOCK_TYPES = frozenset({"text", "callout", "formula", "code", "table", "quiz", "key_points"})
QUICK_BLOCK_LIMIT = 2
SEMANTIC_LABEL_LENGTH = 80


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
            raise ConflictError(
                "canvas blocks do not belong to the study",
                detail={"block_ids": [str(block_id) for block_id in missing_ids]},
            )
        return blocks


async def apply_patch(
    command: PatchCommand,
    *,
    session: AsyncSession,
    wake_channel: StudyWakeChannel,
) -> PatchResult:
    _validate_static_origin_rules(command)
    should_poke = False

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
            await _validate_quick_block_cap(session, command)

            if study.canvas_version != command.expected_canvas_version:
                raise ConflictError(
                    "expected_canvas_version is stale",
                    detail={
                        "expected": command.expected_canvas_version,
                        "actual": study.canvas_version,
                    },
                )

            await _validate_source_refs(session, study, _source_refs(command))
            blocks = list(
                (
                    await session.scalars(
                        select(CanvasBlock)
                        .where(CanvasBlock.study_id == study.id)
                        .order_by(CanvasBlock.position)
                    )
                ).all()
            )
            committed, event_operations = _apply_operations(command, blocks)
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
            session.add_all(
                [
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
            )
            should_poke = True

    if should_poke:
        await wake_channel.poke(command.study_id)
    return result


def _validate_static_origin_rules(command: PatchCommand) -> None:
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
        raise ConflictError("tutor_quick block limit exceeded for this run")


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


async def _validate_source_refs(
    session: AsyncSession,
    study: Study,
    refs: set[tuple[UUID, int]],
) -> None:
    if not refs:
        return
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
            detail={
                "source_refs": [
                    {"source_id": str(source_id), "page_number": page_number}
                    for source_id, page_number in sorted(missing, key=lambda ref: (str(ref[0]), ref[1]))
                ]
            },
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
