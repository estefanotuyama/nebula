"""Seed a populated learner so a reviewer judges the product and not the seed.

make seed creates one Topic and one Study. A reviewer turned loose on that reports "this feels
empty" and is describing the fixture, not the design -- which is exactly how an earlier recon
produced a dead-space finding whose instances mostly did not survive re-examination.

This seeds what a learner a few weeks in actually has: a Topic with a real plan, some of it covered,
studies of varying age, one grounded in an attached deck, and one still untitled.

Usage: FAKE_MODEL=1 uv run python scripts/seed_review_fixture.py
"""

import asyncio
import sys
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from pydantic import TypeAdapter
from sqlalchemy import select

from app.agents.planner.schemas import PlanDraft, PlanDraftItem
from app.canvas.schemas import AppendOperation, Block, PatchCommand
from app.canvas.service import apply_patch
from app.core.config import settings
from app.core.database import async_session, engine
from app.core.dependencies import get_or_create_current_user
from app.core.wake_channel import InMemoryStudyEventBus
from app.plans.service import CoverageService, PlanService
from app.runs.tasks import RunControl
from app.sources.ingestion import SourceIngestionService
from app.sources.service import prepare_source
from app.sources.storage import AssetStorage
from app.studies.models import Study
from app.topics.models import Topic
from tests.fixtures.decks import synthetic_pptx

BLOCK_ADAPTER = TypeAdapter(Block)

TOPIC_NAME = "Concurrency control, end to end"

PLAN = PlanDraft(
    title=TOPIC_NAME,
    overview="Work up from what a transaction guarantees to why real systems relax it.",
    items=(
        PlanDraftItem(
            item_key="atomicity",
            title="What a transaction actually promises",
            objective="Explain atomicity and durability as guarantees, not implementation.",
            prerequisites=(),
            page_ranges=(),
        ),
        PlanDraftItem(
            item_key="anomalies",
            title="The anomalies isolation exists to prevent",
            objective="Name dirty read, non-repeatable read and phantom, with an example of each.",
            prerequisites=("atomicity",),
            page_ranges=(),
        ),
        PlanDraftItem(
            item_key="levels",
            title="Isolation levels as a trade, not a ladder",
            objective="Map each level to the anomalies it permits and what it costs.",
            prerequisites=("anomalies",),
            page_ranges=(),
        ),
        PlanDraftItem(
            item_key="mvcc",
            title="How MVCC gets you snapshot isolation",
            objective="Explain versioned rows and visibility without reaching for locks.",
            prerequisites=("levels",),
            page_ranges=(),
        ),
        PlanDraftItem(
            item_key="write_skew",
            title="Write skew, and why snapshot isolation misses it",
            objective="Work through a two-transaction case snapshot isolation cannot catch.",
            prerequisites=("mvcc",),
            page_ranges=(),
        ),
        PlanDraftItem(
            item_key="serializable",
            title="What serializable costs",
            objective="Compare SSI and two-phase locking on the work each makes you redo.",
            prerequisites=("write_skew",),
            page_ranges=(),
        ),
        PlanDraftItem(
            item_key="practice",
            title="Choosing a level for a real workload",
            objective="Pick and defend a level for three workloads with different read patterns.",
            prerequisites=("serializable",),
            page_ranges=(),
        ),
    ),
)

LESSON_BLOCKS: tuple[dict[str, object], ...] = (
    {"type": "heading", "level": 1, "text": "What a transaction actually promises"},
    {
        "type": "text",
        "style": "lead",
        "content": (
            "A transaction is a promise about what other people can see. Everything else -- the log, "
            "the locks, the versions -- is machinery for keeping it."
        ),
    },
    {
        "type": "key_points",
        "title": "The two guarantees worth separating",
        "items": [
            {"text": "Atomicity is about *partial* work never being visible, not about speed."},
            {"text": "Durability is about surviving a crash after the commit returns, not before it."},
        ],
    },
    {
        "type": "misconception",
        "title": "Transactions are not made of locks",
        "wrong": "A transaction locks the rows it touches for its whole life.",
        "why_wrong": (
            "That describes one implementation. A database using multi-version storage can give the "
            "same guarantee while never blocking a reader."
        ),
        "correct": "A transaction promises an outcome; locking is one way to deliver it.",
    },
    {
        "type": "quiz",
        "quiz_type": "multiple_choice",
        "question": "A commit returns, then the machine loses power. What must be true?",
        "options": [
            "The write survives the restart.",
            "The write is rolled back on restart.",
            "It depends on the isolation level.",
        ],
        "correct_answer": "The write survives the restart.",
        "explanation": "That is durability, and it is what makes the commit's return meaningful.",
    },
)


def _grounded_blocks(source_id: UUID) -> tuple[dict[str, object], ...]:
    """A lesson that cites the deck attached to it.

    The provenance lens only renders when some block carries source_refs. A fixture that attaches a
    deck and cites nothing leaves the surface unreachable and its wording untestable -- which is how
    a blind reviewer found it dead in the seeded product.
    """
    cite = [{"source_id": str(source_id), "page_number": 1}]
    return (
        {"type": "heading", "level": 1, "text": "How B-trees stay balanced"},
        {
            "type": "text",
            "style": "lead",
            "content": (
                "A B-tree never lets one branch grow longer than another. It buys that by refusing "
                "to grow downward at the leaves and growing upward at the root instead."
            ),
            "source_refs": cite,
        },
        {
            "type": "key_points",
            "title": "The invariant doing the work",
            "items": [
                {"text": "Every leaf sits at the same depth, so every lookup costs the same."},
                {"text": "A node splits when it is full, and the split pushes a key up, never down."},
            ],
            "source_refs": [{"source_id": str(source_id), "page_number": 2}],
        },
        {
            "type": "analogy",
            "title": "Why the root is the only thing that moves",
            "base_domain": "A stack of plates you can only add to from underneath",
            "target_domain": "A B-tree gaining a level",
            "mappings": [
                {"base": "Adding a plate at the bottom", "target": "Splitting the root"},
                {"base": "Every plate rises by one", "target": "Every leaf stays the same depth"},
            ],
            "breaks": "Plates are identical; a B-tree's nodes hold different numbers of keys.",
        },
    )


async def _blocks(study_id: UUID, payloads: tuple[dict[str, object], ...]) -> None:
    # An append carries at most three blocks (the patch engine's batch cap), so a five-block lesson
    # lands as consecutive patches the same way a real composition does.
    blocks = tuple(BLOCK_ADAPTER.validate_python(payload) for payload in payloads)
    wake_channel = InMemoryStudyEventBus()
    canvas_version = 0
    for start in range(0, len(blocks), 3):
        command = PatchCommand(
            command_id=uuid4(),
            study_id=study_id,
            origin="composer",
            expected_canvas_version=canvas_version,
            operations=(AppendOperation(blocks=blocks[start : start + 3]),),
        )
        async with async_session() as session:
            result = await apply_patch(command, session=session, wake_channel=wake_channel)
        canvas_version = result.canvas_version


async def _age(study_id: UUID, days: float) -> None:
    async with async_session() as session, session.begin():
        study = await session.get(Study, study_id)
        if study is not None:
            study.last_activity_at = datetime.now(UTC) - timedelta(days=days)


async def _seed() -> str | None:
    # Re-running must not fan out duplicates. It did once, and four identically-named topics in the
    # sidebar read as a product bug rather than a seeding accident. Refusing is the non-destructive
    # half of idempotence; cleaning by title is not safe here, because a learner's own study can
    # legitimately be called "Untitled study".
    async with async_session() as session:
        existing = await session.scalar(select(Topic).where(Topic.name == TOPIC_NAME))
        if existing is not None:
            return None

    storage = AssetStorage(settings.assets_dir)
    bus = InMemoryStudyEventBus()
    plans = PlanService(session_factory=async_session, wake_channel=bus)
    coverage = CoverageService(session_factory=async_session, wake_channel=bus)

    async with async_session() as session, session.begin():
        user = await get_or_create_current_user(session)
        origin = Study(
            user_id=user.id,
            topic_id=None,
            title="Planning concurrency control",
            language="en",
            canvas_version=0,
            last_activity_at=datetime.now(UTC),
        )
        session.add(origin)
        await session.flush()
        user_id, origin_id = user.id, origin.id

    plan_id = await plans.create_draft(study_id=origin_id, user_id=user_id)
    stored = await plans.store_draft(
        study_id=origin_id,
        user_id=user_id,
        plan_id=plan_id,
        expected_version=0,
        goal="Understand concurrency control well enough to choose an isolation level and defend it.",
        draft=PLAN,
        source_ids=(),
    )
    adoption = await plans.adopt(
        study_id=origin_id,
        user_id=user_id,
        plan_id=plan_id,
        version=stored.version,
        topic_id=None,
        new_topic=None,
        plan_item_id=None,
    )

    # Three items launched, two of them finished: a plan mid-flight reads differently from an
    # untouched one, and "some covered" is the state every progress affordance is designed for.
    for index, (state, days) in enumerate((("covered", 9.0), ("covered", 4.0), ("in_progress", 0.2))):
        launch = await plans.start_lesson(
            user_id=user_id,
            topic_id=adoption.topic_id,
            plan_item_id=stored.snapshot.items[index].plan_item_id,
            client_request_id=uuid4(),
        )
        if index == 0:
            await _blocks(launch.study_id, LESSON_BLOCKS)
        await coverage.mark_coverage(
            study_id=launch.study_id,
            user_id=user_id,
            run_id=launch.run_id,
            plan_item_id=stored.snapshot.items[index].plan_item_id,
            state=state,
            evidence="Seeded review fixture.",
        )
        await _age(launch.study_id, days)

    async with async_session() as session, session.begin():
        standalone = [
            Study(
                user_id=user_id,
                topic_id=None,
                title=title,
                language="en",
                canvas_version=0,
                last_activity_at=datetime.now(UTC) - timedelta(days=days),
            )
            for title, days in (
                ("How B-trees stay balanced", 16.0),
                ("Why LSM trees trade reads for writes", 6.0),
                ("Untitled study", 0.05),
            )
        ]
        session.add_all(standalone)
        await session.flush()
        grounded_id = standalone[0].id
        source = prepare_source(
            storage,
            user_id=user_id,
            study_id=grounded_id,
            filename="storage-engines.pptx",
            content=synthetic_pptx(),
            max_bytes=settings.source_max_bytes,
        )
        session.add(source)
        await session.flush()
        source_id = source.id

    ingestion = SourceIngestionService(
        session_factory=async_session,
        storage=storage,
        wake_channel=bus,
        max_bytes=settings.source_max_bytes,
        max_pages=settings.source_max_pages,
        timeout_seconds=settings.source_parse_timeout_seconds,
    )
    # Parse first: _validate_source_refs resolves every citation against real pages, so a grounded
    # block written before ingestion would be rejected.
    await ingestion.run_ingestion(source_id, RunControl())
    await _blocks(grounded_id, _grounded_blocks(source_id))
    await _age(grounded_id, 16.0)
    return f"/topics/{adoption.topic_id}"


async def _main() -> None:
    try:
        topic_path = await _seed()
    finally:
        await engine.dispose()
    if topic_path is None:
        sys.stdout.write(
            f"A {TOPIC_NAME!r} topic already exists, so nothing was seeded. "
            "Remove it first if you want a fresh fixture.\n"
        )
        return
    sys.stdout.write(
        f"Seeded a review fixture: {topic_path} (7-item plan, 2 covered, 1 in progress) "
        "plus three standalone studies, one grounded in a deck and one still untitled.\n"
    )


def main() -> None:
    asyncio.run(_main())


if __name__ == "__main__":
    main()
