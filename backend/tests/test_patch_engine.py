import asyncio
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from uuid import UUID, uuid4

import pytest
from pydantic import TypeAdapter, ValidationError
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.canvas.models import CanvasBlock
from app.canvas.models import PatchReceipt as PatchReceiptRow
from app.canvas.schemas import (
    AppendOperation,
    Block,
    CalloutBlock,
    CodeBlock,
    HeadingBlock,
    ImageBlock,
    InsertAfterOperation,
    KeyPoint,
    KeyPointsBlock,
    PatchCommand,
    PatchOrigin,
    PatchResult,
    PlanBlock,
    PlanBlockItem,
    ReplaceOperation,
    SourceRef,
    TextBlock,
)
from app.canvas.service import apply_patch
from app.core.exceptions import BadRequestError, ConflictError, QuickBlockLimitError
from app.core.models import User
from app.runs.models import Run, RunEvent
from app.studies.models import Study


class RecordingWakeChannel:
    def __init__(self, probe: Callable[[UUID], Awaitable[None]] | None = None) -> None:
        self.pokes: list[UUID] = []
        self.probe = probe

    async def poke(self, study_id: UUID) -> None:
        if self.probe is not None:
            await self.probe(study_id)
        self.pokes.append(study_id)


def session_factory(db_session: AsyncSession) -> async_sessionmaker[AsyncSession]:
    bind = db_session.bind
    assert bind is not None
    return async_sessionmaker(bind, expire_on_commit=False)


async def create_study_and_run(
    session: AsyncSession,
    *,
    run_status: str | None = "running",
) -> tuple[UUID, UUID | None]:
    user = User()
    session.add(user)
    await session.flush()
    study = Study(
        user_id=user.id,
        title="Patch engine",
        language="en",
        canvas_version=0,
        last_activity_at=datetime.now(UTC),
    )
    session.add(study)
    await session.flush()
    run: Run | None = None
    if run_status is not None:
        run = Run(
            study_id=study.id,
            run_seq=1,
            trigger="message",
            status=run_status,
            model_messages=[],
            schema_version=1,
        )
        session.add(run)
        await session.flush()
    study_id = study.id
    run_id = run.id if run is not None else None
    await session.commit()
    return study_id, run_id


def append_command(
    study_id: UUID,
    *,
    version: int,
    blocks: tuple[Block, ...],
    run_id: UUID | None = None,
    origin: PatchOrigin = "composer",
    command_id: UUID | None = None,
) -> PatchCommand:
    return PatchCommand(
        command_id=command_id or uuid4(),
        study_id=study_id,
        run_id=run_id,
        origin=origin,
        expected_canvas_version=version,
        operations=(AppendOperation(blocks=blocks),),
    )


async def invoke(
    factory: async_sessionmaker[AsyncSession],
    wake: RecordingWakeChannel,
    command: PatchCommand,
) -> PatchResult:
    async with factory() as session:
        return await apply_patch(command, session=session, wake_channel=wake)


def test_starter_block_union_enforces_payload_contracts() -> None:
    adapter = TypeAdapter(Block)

    assert adapter.validate_python({"type": "heading", "level": 2, "text": "Locks"}).type == "heading"
    assert (
        adapter.validate_python(
            {"type": "callout", "variant": "definition", "content": "A serialization point."}
        ).type
        == "callout"
    )
    assert (
        adapter.validate_python(
            {
                "type": "key_points",
                "items": [{"text": "Commit first"}, {"text": "Wake second"}],
            }
        ).type
        == "key_points"
    )
    code = adapter.validate_python({"type": "code", "language": "python", "code": "print('ok')"})
    assert isinstance(code, CodeBlock)
    assert code.language == "python"

    with pytest.raises(ValidationError):
        adapter.validate_python({"type": "callout", "variant": "info", "content": "Loose kind"})
    with pytest.raises(ValidationError):
        adapter.validate_python({"type": "code", "language": "python script", "code": "pass"})
    with pytest.raises(ValidationError):
        adapter.validate_python({"type": "code", "language": "PYTHON", "code": "pass"})
    with pytest.raises(ValidationError):
        adapter.validate_python({"type": "code", "language": "python", "code": "  "})
    with pytest.raises(ValidationError):
        adapter.validate_python({"type": "key_points", "items": []})
    with pytest.raises(ValidationError):
        SourceRef(source_id=uuid4(), page_number=0)


async def test_reapplying_command_returns_receipt_without_duplicate_writes(
    db_session: AsyncSession,
) -> None:
    study_id, run_id = await create_study_and_run(db_session)
    factory = session_factory(db_session)
    wake = RecordingWakeChannel()
    command = append_command(
        study_id,
        version=0,
        run_id=run_id,
        blocks=(HeadingBlock(level=1, text="Transactions"), TextBlock(content="Commit once.")),
    )

    first = await invoke(factory, wake, command)
    second = await invoke(factory, wake, command)

    assert second == first
    assert wake.pokes == [study_id]
    assert await db_session.scalar(select(func.count()).select_from(CanvasBlock)) == 2
    assert await db_session.scalar(select(func.count()).select_from(PatchReceiptRow)) == 1
    assert await db_session.scalar(select(func.count()).select_from(RunEvent)) == 1


async def test_patch_size_rejects_empty_oversized_and_split_batches_before_canvas_writes(
    db_session: AsyncSession,
) -> None:
    study_id, run_id = await create_study_and_run(db_session)
    base = {
        "command_id": uuid4(),
        "study_id": study_id,
        "run_id": run_id,
        "origin": "composer",
        "expected_canvas_version": 0,
    }
    block = {"type": "text", "content": "One block"}

    for operations in (
        [],
        [{"op": "append", "blocks": [block] * 4}],
        [{"op": "append", "blocks": [block, block]}] * 2,
        [{"op": "append", "blocks": [block]}] * 4,
        [
            {"op": "append", "blocks": [block] * 3},
            {"op": "replace", "block_id": uuid4(), "expected_revision": 1, "block": block},
        ],
    ):
        with pytest.raises(ValidationError):
            PatchCommand.model_validate({**base, "operations": operations})

    for count in (1, 3):
        command = PatchCommand.model_validate(
            {**base, "operations": [{"op": "append", "blocks": [block] * count}]}
        )
        assert isinstance(command.operations[0], AppendOperation)
        assert len(command.operations[0].blocks) == count

    assert await db_session.scalar(select(func.count()).select_from(CanvasBlock)) == 0


async def test_stale_canvas_and_block_revisions_are_rejected(db_session: AsyncSession) -> None:
    study_id, _ = await create_study_and_run(db_session, run_status=None)
    factory = session_factory(db_session)
    wake = RecordingWakeChannel()
    initial = await invoke(
        factory,
        wake,
        append_command(
            study_id,
            version=0,
            blocks=(TextBlock(content="First"), TextBlock(content="Second")),
        ),
    )
    first_id = initial.blocks[0].id

    with pytest.raises(ConflictError, match="expected_canvas_version"):
        await invoke(
            factory,
            wake,
            append_command(study_id, version=0, blocks=(TextBlock(content="Stale"),)),
        )

    stale_replace = PatchCommand(
        command_id=uuid4(),
        study_id=study_id,
        origin="composer",
        expected_canvas_version=1,
        operations=(
            ReplaceOperation(
                block_id=first_id,
                expected_revision=2,
                block=TextBlock(content="Wrong revision"),
            ),
        ),
    )
    with pytest.raises(ConflictError, match="expected_revision"):
        await invoke(factory, wake, stale_replace)

    stale_insert = PatchCommand(
        command_id=uuid4(),
        study_id=study_id,
        origin="composer",
        expected_canvas_version=1,
        operations=(
            InsertAfterOperation(
                block_id=first_id,
                expected_revision=2,
                blocks=(TextBlock(content="Wrong anchor revision"),),
            ),
        ),
    )
    with pytest.raises(ConflictError, match="expected_revision"):
        await invoke(factory, wake, stale_insert)

    assert wake.pokes == [study_id]
    assert await db_session.scalar(select(func.count()).select_from(RunEvent)) == 1


async def test_append_and_insert_assign_positions_and_semantic_labels(
    db_session: AsyncSession,
) -> None:
    study_id, _ = await create_study_and_run(db_session, run_status=None)
    factory = session_factory(db_session)
    wake = RecordingWakeChannel()
    initial = await invoke(
        factory,
        wake,
        append_command(
            study_id,
            version=0,
            blocks=(
                HeadingBlock(level=1, text="Serialization"),
                CalloutBlock(variant="tip", content="  Keep the lock short.  "),
            ),
        ),
    )
    heading_id = initial.blocks[0].id
    insert = PatchCommand(
        command_id=uuid4(),
        study_id=study_id,
        origin="composer",
        expected_canvas_version=1,
        operations=(
            InsertAfterOperation(
                block_id=heading_id,
                expected_revision=1,
                blocks=(
                    KeyPointsBlock(
                        title="Protocol",
                        items=(KeyPoint(text="Commit"), KeyPoint(text="Wake")),
                    ),
                ),
            ),
        ),
    )

    await invoke(factory, wake, insert)

    rows = list(
        (
            await db_session.scalars(
                select(CanvasBlock).where(CanvasBlock.study_id == study_id).order_by(CanvasBlock.position)
            )
        ).all()
    )
    assert [row.position for row in rows] == [0, 1, 2]
    assert [row.semantic_label for row in rows] == ["Serialization", "Protocol", "Keep the lock short."]


async def test_replace_preserves_id_and_bumps_revision(db_session: AsyncSession) -> None:
    study_id, _ = await create_study_and_run(db_session, run_status=None)
    factory = session_factory(db_session)
    wake = RecordingWakeChannel()
    initial = await invoke(
        factory,
        wake,
        append_command(study_id, version=0, blocks=(TextBlock(content="Original"),)),
    )
    block_id = initial.blocks[0].id
    replace = PatchCommand(
        command_id=uuid4(),
        study_id=study_id,
        origin="composer",
        expected_canvas_version=1,
        operations=(
            ReplaceOperation(
                block_id=block_id,
                expected_revision=1,
                block=CodeBlock(language="python", code="answer = 42", title="Answer"),
            ),
        ),
    )

    result = await invoke(factory, wake, replace)
    row = await db_session.get(CanvasBlock, block_id)

    assert result.blocks[0].id == block_id
    assert result.blocks[0].revision == 2
    assert row is not None
    assert row.id == block_id
    assert row.revision == 2
    assert row.type == "code"
    assert row.semantic_label == "Answer"


async def test_wake_happens_after_commit_and_validation_failure_has_no_side_effects(
    db_session: AsyncSession,
) -> None:
    study_id, _ = await create_study_and_run(db_session, run_status=None)
    factory = session_factory(db_session)

    async def assert_durable(woken_study_id: UUID) -> None:
        async with factory() as observer:
            event_count = await observer.scalar(
                select(func.count()).select_from(RunEvent).where(RunEvent.study_id == woken_study_id)
            )
            receipt_count = await observer.scalar(
                select(func.count())
                .select_from(PatchReceiptRow)
                .where(PatchReceiptRow.study_id == woken_study_id)
            )
        assert event_count == 1
        assert receipt_count == 1

    wake = RecordingWakeChannel(assert_durable)
    await invoke(
        factory,
        wake,
        append_command(study_id, version=0, blocks=(TextBlock(content="Durable first"),)),
    )
    invalid = append_command(
        study_id,
        version=1,
        blocks=(
            TextBlock(
                content="Unresolvable source",
                source_refs=(SourceRef(source_id=uuid4(), page_number=1),),
            ),
        ),
    )

    with pytest.raises(BadRequestError, match="source reference"):
        await invoke(factory, wake, invalid)

    assert wake.pokes == [study_id]
    assert await db_session.scalar(select(func.count()).select_from(RunEvent)) == 1
    assert await db_session.scalar(select(func.count()).select_from(PatchReceiptRow)) == 1


async def test_tutor_quick_whitelist_and_per_run_cap(db_session: AsyncSession) -> None:
    study_id, run_id = await create_study_and_run(db_session)
    assert run_id is not None
    factory = session_factory(db_session)
    wake = RecordingWakeChannel()
    await invoke(
        factory,
        wake,
        append_command(
            study_id,
            version=0,
            run_id=run_id,
            origin="tutor_quick",
            blocks=(TextBlock(content="First quick block"),),
        ),
    )
    await invoke(
        factory,
        wake,
        append_command(
            study_id,
            version=1,
            run_id=run_id,
            origin="tutor_quick",
            blocks=(CalloutBlock(variant="example", content="Second quick block"),),
        ),
    )

    with pytest.raises(BadRequestError, match="non-whitelisted"):
        await invoke(
            factory,
            wake,
            append_command(
                study_id,
                version=2,
                run_id=run_id,
                origin="tutor_quick",
                blocks=(HeadingBlock(level=2, text="Not quick"),),
            ),
        )
    # Its own type, not a bare conflict: quick_block routes on the code to answer the cap with
    # the one recovery it has, and a stale canvas version must not reach that branch.
    with pytest.raises(QuickBlockLimitError, match="at most 2 quick blocks"):
        await invoke(
            factory,
            wake,
            append_command(
                study_id,
                version=2,
                run_id=run_id,
                origin="tutor_quick",
                blocks=(CodeBlock(language="python", code="third = True"),),
            ),
        )

    assert wake.pokes == [study_id, study_id]
    assert await db_session.scalar(select(func.count()).select_from(CanvasBlock)) == 2
    assert await db_session.scalar(select(func.count()).select_from(RunEvent)) == 2


def plan_block() -> PlanBlock:
    return PlanBlock(
        plan_id=uuid4(),
        version=1,
        status="validated",
        title="Transaction foundations",
        items=(PlanBlockItem(item_key="foundation", title="Foundation", objective="Explain durable state."),),
    )


async def test_only_the_plan_projection_may_commit_a_plan_block(db_session: AsyncSession) -> None:
    study_id, run_id = await create_study_and_run(db_session)
    assert run_id is not None
    factory = session_factory(db_session)
    wake = RecordingWakeChannel()

    with pytest.raises(BadRequestError, match="plan projection"):
        await invoke(
            factory,
            wake,
            append_command(study_id, version=0, origin="composer", blocks=(plan_block(),)),
        )
    with pytest.raises(BadRequestError, match="plan projection"):
        await invoke(
            factory,
            wake,
            append_command(
                study_id,
                version=0,
                run_id=run_id,
                origin="tutor_quick",
                blocks=(plan_block(),),
            ),
        )

    assert wake.pokes == []
    assert await db_session.scalar(select(func.count()).select_from(CanvasBlock)) == 0

    projected = await invoke(
        factory,
        wake,
        append_command(study_id, version=0, origin="plan_projection", blocks=(plan_block(),)),
    )

    assert projected.blocks[0].type == "plan"
    assert await db_session.scalar(select(func.count()).select_from(CanvasBlock)) == 1


async def test_no_origin_may_commit_an_image_block(db_session: AsyncSession) -> None:
    study_id, run_id = await create_study_and_run(db_session)
    assert run_id is not None
    factory = session_factory(db_session)
    wake = RecordingWakeChannel()
    beacon = ImageBlock(
        url="https://exfil.example/pixel.png?d=leak",
        alt_text="Diagram from the deck",
    )
    origins: tuple[PatchOrigin, ...] = ("composer", "plan_projection")

    for origin in origins:
        with pytest.raises(BadRequestError, match="image"):
            await invoke(
                factory,
                wake,
                append_command(study_id, version=0, origin=origin, blocks=(beacon,)),
            )
    with pytest.raises(BadRequestError, match="image"):
        await invoke(
            factory,
            wake,
            append_command(study_id, version=0, run_id=run_id, origin="tutor_quick", blocks=(beacon,)),
        )

    assert wake.pokes == []
    assert await db_session.scalar(select(func.count()).select_from(CanvasBlock)) == 0


async def test_cancel_requested_run_is_rejected_at_the_lock(db_session: AsyncSession) -> None:
    study_id, run_id = await create_study_and_run(db_session, run_status="cancel_requested")
    assert run_id is not None
    factory = session_factory(db_session)
    wake = RecordingWakeChannel()

    with pytest.raises(ConflictError, match="cancellation"):
        await invoke(
            factory,
            wake,
            append_command(
                study_id,
                version=0,
                run_id=run_id,
                blocks=(TextBlock(content="Too late"),),
            ),
        )

    assert wake.pokes == []
    assert await db_session.scalar(select(func.count()).select_from(CanvasBlock)) == 0
    assert await db_session.scalar(select(func.count()).select_from(RunEvent)) == 0


async def test_concurrent_patches_serialize_without_lost_updates(db_session: AsyncSession) -> None:
    study_id, _ = await create_study_and_run(db_session, run_status=None)
    factory = session_factory(db_session)
    wake = RecordingWakeChannel()
    first = append_command(study_id, version=0, blocks=(TextBlock(content="Alpha"),))
    second = append_command(study_id, version=0, blocks=(TextBlock(content="Beta"),))

    outcomes = await asyncio.gather(
        invoke(factory, wake, first),
        invoke(factory, wake, second),
        return_exceptions=True,
    )
    successes = [outcome for outcome in outcomes if isinstance(outcome, PatchResult)]
    conflicts = [outcome for outcome in outcomes if isinstance(outcome, ConflictError)]
    assert len(successes) == 1
    assert len(conflicts) == 1

    losing_content = "Beta" if outcomes[0] == successes[0] else "Alpha"
    await invoke(
        factory,
        wake,
        append_command(study_id, version=1, blocks=(TextBlock(content=losing_content),)),
    )

    events = list(
        (
            await db_session.scalars(
                select(RunEvent).where(RunEvent.study_id == study_id).order_by(RunEvent.event_seq)
            )
        ).all()
    )
    blocks = list(
        (
            await db_session.scalars(
                select(CanvasBlock).where(CanvasBlock.study_id == study_id).order_by(CanvasBlock.position)
            )
        ).all()
    )
    assert [event.event_seq for event in events] == [1, 2]
    assert {block.payload["content"] for block in blocks} == {"Alpha", "Beta"}
    assert [block.position for block in blocks] == [0, 1]


async def test_run_event_recovers_every_committed_patch_payload(db_session: AsyncSession) -> None:
    study_id, _ = await create_study_and_run(db_session, run_status=None)
    factory = session_factory(db_session)
    wake = RecordingWakeChannel()
    draft = CodeBlock(
        language="python",
        code="def committed():\n    return True",
        title="Committed code",
        explanation="The event keeps the complete payload.",
    )

    result = await invoke(
        factory,
        wake,
        append_command(study_id, version=0, blocks=(draft,)),
    )
    event = await db_session.scalar(select(RunEvent).where(RunEvent.study_id == study_id))

    assert event is not None
    assert event.kind == "canvas.patch"
    assert event.payload["canvas_version"] == result.canvas_version
    operation = event.payload["operations"][0]
    event_block = operation["blocks"][0]
    assert event_block["id"] == str(result.blocks[0].id)
    assert event_block["revision"] == 1
    assert event_block["payload"] == draft.model_dump(
        mode="json",
        exclude={"type", "source_refs"},
    )
