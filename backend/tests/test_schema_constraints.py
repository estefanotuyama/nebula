import warnings
from datetime import UTC, datetime
from uuid import UUID, uuid4

import pytest
from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError, SAWarning
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.schema import sort_tables

from app.canvas.models import CanvasBlock, IllustrationJob, PatchReceipt
from app.core.database import Base
from app.core.dependencies import get_or_create_current_user
from app.core.models import User
from app.memory.models import LearnerNote
from app.plans.models import Plan, PlanItem, PlanItemCoverage, PlanVersion
from app.runs.models import InteractionEvent, Run, RunEvent
from app.sources.models import Source
from app.studies.models import Study, StudyMessage
from app.topics.models import Topic


async def create_user(session: AsyncSession) -> User:
    user = User()
    session.add(user)
    await session.flush()
    return user


async def create_topic(session: AsyncSession, user_id: UUID) -> Topic:
    topic = Topic(user_id=user_id, name="Topic", goal="Learn")
    session.add(topic)
    await session.flush()
    return topic


async def create_study(session: AsyncSession, user_id: UUID, topic_id: UUID | None = None) -> Study:
    study = Study(
        user_id=user_id,
        topic_id=topic_id,
        title="Study",
        language="en",
        canvas_version=0,
        last_activity_at=datetime.now(UTC),
    )
    session.add(study)
    await session.flush()
    return study


async def create_run(session: AsyncSession, study_id: UUID, *, status: str = "queued") -> Run:
    run = Run(
        study_id=study_id,
        run_seq=1,
        trigger="message",
        status=status,
        model_messages=[],
        schema_version=1,
    )
    session.add(run)
    await session.flush()
    return run


async def create_block(session: AsyncSession, study_id: UUID, position: int) -> CanvasBlock:
    block = CanvasBlock(
        study_id=study_id,
        position=position,
        type="text",
        revision=1,
        status="active",
        semantic_label="Text",
        payload={},
    )
    session.add(block)
    await session.flush()
    return block


def learner_note(*, user_id: UUID, scope: str, topic_id: UUID | None = None) -> LearnerNote:
    return LearnerNote(
        user_id=user_id,
        scope=scope,
        topic_id=topic_id,
        concept_key="concept",
        kind="struggle",
        observation="Needs practice",
        basis="stated",
        status="active",
        evidence_refs=[],
        last_observed_at=datetime.now(UTC),
    )


async def assert_commit_rejected(session: AsyncSession) -> None:
    with pytest.raises(IntegrityError):
        await session.commit()
    await session.rollback()


def test_model_metadata_is_topologically_sortable() -> None:
    with warnings.catch_warnings():
        warnings.simplefilter("error", SAWarning)
        sort_tables(Base.metadata.tables.values())


async def test_current_user_gets_or_creates_the_earliest_user(db_session: AsyncSession) -> None:
    current = await get_or_create_current_user(db_session)
    await db_session.commit()

    newer_user = User(created_at=datetime(2030, 1, 2, tzinfo=UTC))
    db_session.add(newer_user)
    await db_session.commit()

    assert (await get_or_create_current_user(db_session)).id == current.id


async def test_learner_note_scope_uniques_and_check(db_session: AsyncSession) -> None:
    user = await create_user(db_session)
    topic = await create_topic(db_session, user.id)

    db_session.add(learner_note(user_id=user.id, scope="user"))
    await db_session.commit()
    user_id = user.id
    topic_id = topic.id

    db_session.add(learner_note(user_id=user_id, scope="user"))
    await assert_commit_rejected(db_session)

    db_session.add(learner_note(user_id=user_id, scope="topic", topic_id=topic_id))
    await db_session.commit()

    db_session.add(learner_note(user_id=user_id, scope="topic", topic_id=topic_id))
    await assert_commit_rejected(db_session)

    db_session.add(learner_note(user_id=user_id, scope="user", topic_id=topic_id))
    await assert_commit_rejected(db_session)

    db_session.add(learner_note(user_id=user_id, scope="topic"))
    await assert_commit_rejected(db_session)


async def test_block_position_constraint_is_deferrable(db_session: AsyncSession) -> None:
    user = await create_user(db_session)
    study = await create_study(db_session, user.id)
    await create_block(db_session, study.id, 0)
    await create_block(db_session, study.id, 1)
    await create_block(db_session, study.id, 2)
    await db_session.commit()

    await db_session.execute(
        update(CanvasBlock)
        .where(CanvasBlock.study_id == study.id, CanvasBlock.position >= 1)
        .values(position=CanvasBlock.position + 1)
    )
    db_session.add(
        CanvasBlock(
            study_id=study.id,
            position=1,
            type="text",
            revision=1,
            status="active",
            semantic_label="Inserted",
            payload={},
        )
    )
    await db_session.commit()

    db_session.add(
        CanvasBlock(
            study_id=study.id,
            position=1,
            type="text",
            revision=1,
            status="active",
            semantic_label="Duplicate",
            payload={},
        )
    )
    await assert_commit_rejected(db_session)


async def test_one_active_run_per_study(db_session: AsyncSession) -> None:
    user = await create_user(db_session)
    study = await create_study(db_session, user.id)
    await create_run(db_session, study.id, status="running")
    await db_session.commit()

    db_session.add(
        Run(
            study_id=study.id,
            run_seq=2,
            trigger="message",
            status="running",
            model_messages=[],
            schema_version=1,
        )
    )
    await assert_commit_rejected(db_session)


async def test_study_creation_idempotency_key_is_partial_unique(db_session: AsyncSession) -> None:
    user = await create_user(db_session)
    user_id = user.id
    await create_study(db_session, user_id)
    await create_study(db_session, user_id)
    await db_session.commit()

    request_id = uuid4()
    db_session.add(
        Study(
            user_id=user_id,
            client_request_id=request_id,
            title="Idempotent study",
            language="en",
            canvas_version=0,
            last_activity_at=datetime.now(UTC),
        )
    )
    await db_session.commit()

    db_session.add(
        Study(
            user_id=user_id,
            client_request_id=request_id,
            title="Duplicate request",
            language="en",
            canvas_version=0,
            last_activity_at=datetime.now(UTC),
        )
    )
    await assert_commit_rejected(db_session)


async def test_one_accepted_plan_per_topic(db_session: AsyncSession) -> None:
    user = await create_user(db_session)
    topic = await create_topic(db_session, user.id)
    db_session.add(Plan(topic_id=topic.id, status="accepted", latest_version=1))
    await db_session.commit()

    db_session.add(Plan(topic_id=topic.id, status="accepted", latest_version=1))
    await assert_commit_rejected(db_session)


async def test_composite_foreign_keys_enforce_ownership(db_session: AsyncSession) -> None:
    owner = await create_user(db_session)
    other_user = await create_user(db_session)
    other_topic = await create_topic(db_session, other_user.id)
    await db_session.commit()
    owner_id = owner.id
    other_topic_id = other_topic.id

    db_session.add(
        Study(
            user_id=owner_id,
            topic_id=other_topic_id,
            title="Invalid study",
            language="en",
            canvas_version=0,
            last_activity_at=datetime.now(UTC),
        )
    )
    await assert_commit_rejected(db_session)

    db_session.add(
        Source(
            user_id=owner_id,
            topic_id=other_topic_id,
            filename="deck.pdf",
            storage_key="deck.pdf",
            mime="application/pdf",
            bytes=1,
            content_hash="hash",
            status="uploaded",
        )
    )
    await assert_commit_rejected(db_session)

    db_session.add(learner_note(user_id=owner_id, scope="topic", topic_id=other_topic_id))
    await assert_commit_rejected(db_session)


async def test_source_and_accepted_plan_checks(db_session: AsyncSession) -> None:
    user = await create_user(db_session)
    await db_session.commit()

    db_session.add(
        Source(
            user_id=user.id,
            filename="deck.pdf",
            storage_key="deck.pdf",
            mime="application/pdf",
            bytes=1,
            content_hash="hash",
            status="uploaded",
        )
    )
    await assert_commit_rejected(db_session)

    db_session.add(Plan(status="accepted", latest_version=1))
    await assert_commit_rejected(db_session)


@pytest.mark.parametrize(
    ("factory", "invalid_value"),
    [
        ("study_message_role", "system"),
        ("run_trigger", "manual"),
        ("run_status", "paused"),
        ("block_type", "video"),
        ("block_status", "archived"),
        ("plan_status", "published"),
        ("coverage_state", "mastered"),
        ("note_scope", "study"),
        ("note_kind", "fact"),
        ("note_basis", "observed"),
        ("note_status", "deleted"),
        ("interaction_delivery", "later"),
        ("illustration_status", "pending"),
        ("source_status", "processing"),
    ],
)
async def test_enum_checks_reject_invalid_values(
    db_session: AsyncSession, factory: str, invalid_value: str
) -> None:
    user = await create_user(db_session)
    study = await create_study(db_session, user.id)
    block = await create_block(db_session, study.id, 0)
    plan = Plan(status="draft", latest_version=1)
    db_session.add(plan)
    await db_session.flush()
    item = PlanItem(plan_id=plan.id, item_key="item")
    db_session.add(item)
    await db_session.flush()
    await db_session.commit()

    invalid_row: object
    if factory == "study_message_role":
        invalid_row = StudyMessage(study_id=study.id, seq=1, role=invalid_value, content="Hello")
    elif factory == "run_trigger":
        invalid_row = Run(
            study_id=study.id,
            run_seq=1,
            trigger=invalid_value,
            status="queued",
            model_messages=[],
            schema_version=1,
        )
    elif factory == "run_status":
        invalid_row = Run(
            study_id=study.id,
            run_seq=1,
            trigger="message",
            status=invalid_value,
            model_messages=[],
            schema_version=1,
        )
    elif factory == "block_type":
        invalid_row = CanvasBlock(
            study_id=study.id,
            position=1,
            type=invalid_value,
            revision=1,
            status="active",
            semantic_label="Invalid",
            payload={},
        )
    elif factory == "block_status":
        invalid_row = CanvasBlock(
            study_id=study.id,
            position=1,
            type="text",
            revision=1,
            status=invalid_value,
            semantic_label="Invalid",
            payload={},
        )
    elif factory == "plan_status":
        invalid_row = Plan(status=invalid_value, latest_version=1)
    elif factory == "coverage_state":
        invalid_row = PlanItemCoverage(plan_item_id=item.id, state=invalid_value)
    elif factory == "note_scope":
        invalid_row = learner_note(user_id=user.id, scope=invalid_value)
    elif factory == "note_kind":
        invalid_row = learner_note(user_id=user.id, scope="user")
        invalid_row.kind = invalid_value
    elif factory == "note_basis":
        invalid_row = learner_note(user_id=user.id, scope="user")
        invalid_row.basis = invalid_value
    elif factory == "note_status":
        invalid_row = learner_note(user_id=user.id, scope="user")
        invalid_row.status = invalid_value
    elif factory == "interaction_delivery":
        invalid_row = InteractionEvent(
            event_id=uuid4(),
            study_id=study.id,
            block_id=block.id,
            block_revision=1,
            kind="quiz_answer",
            payload={},
            delivery=invalid_value,
            occurred_at=datetime.now(UTC),
        )
    elif factory == "illustration_status":
        invalid_row = IllustrationJob(
            study_id=study.id,
            block_id=block.id,
            expected_block_revision=1,
            status=invalid_value,
            request={},
            attempts=0,
        )
    else:
        invalid_row = Source(
            user_id=user.id,
            study_id=study.id,
            filename="deck.pdf",
            storage_key="deck.pdf",
            mime="application/pdf",
            bytes=1,
            content_hash="hash",
            status=invalid_value,
        )

    db_session.add(invalid_row)
    await assert_commit_rejected(db_session)


async def test_run_and_event_sequences_are_unique(db_session: AsyncSession) -> None:
    user = await create_user(db_session)
    study = await create_study(db_session, user.id)
    run = await create_run(db_session, study.id)
    db_session.add(RunEvent(study_id=study.id, event_seq=1, kind="run.started", payload={}))
    await db_session.commit()
    study_id = study.id
    run_id = run.id

    db_session.add(
        Run(
            study_id=study_id,
            run_seq=1,
            trigger="interaction",
            status="queued",
            model_messages=[],
            schema_version=1,
        )
    )
    await assert_commit_rejected(db_session)

    db_session.add(RunEvent(study_id=study_id, event_seq=1, run_id=run_id, kind="run.failed", payload={}))
    await assert_commit_rejected(db_session)


async def test_closed_attempt_is_unique_per_block_revision(db_session: AsyncSession) -> None:
    user = await create_user(db_session)
    study = await create_study(db_session, user.id)
    block = await create_block(db_session, study.id, 0)
    db_session.add(
        InteractionEvent(
            event_id=uuid4(),
            study_id=study.id,
            block_id=block.id,
            block_revision=1,
            kind="quiz_answer",
            payload={},
            delivery="queued",
            occurred_at=datetime.now(UTC),
        )
    )
    await db_session.commit()

    db_session.add(
        InteractionEvent(
            event_id=uuid4(),
            study_id=study.id,
            block_id=block.id,
            block_revision=1,
            kind="predict_reveal_flip",
            payload={},
            delivery="queued",
            occurred_at=datetime.now(UTC),
        )
    )
    await assert_commit_rejected(db_session)


async def test_accepted_plan_version_must_exist(db_session: AsyncSession) -> None:
    plan = Plan(status="draft", latest_version=1)
    db_session.add(plan)
    await db_session.commit()

    db_session.add(PlanVersion(plan_id=plan.id, version=1, snapshot={}))
    await db_session.commit()

    plan.accepted_version = 1
    await db_session.commit()

    plan.accepted_version = 2
    await assert_commit_rejected(db_session)


async def test_study_cascade_and_plan_origin_set_null(db_session: AsyncSession) -> None:
    user = await create_user(db_session)
    study = await create_study(db_session, user.id)
    run = await create_run(db_session, study.id)
    block = await create_block(db_session, study.id, 0)
    message = StudyMessage(
        study_id=study.id,
        seq=1,
        run_id=run.id,
        role="assistant",
        content="Answer",
        pinned_block_id=block.id,
    )
    event = RunEvent(study_id=study.id, event_seq=1, run_id=run.id, kind="run.completed", payload={})
    plan = Plan(origin_study_id=study.id, status="draft", latest_version=1)
    db_session.add_all(
        [message, event, plan, PatchReceipt(command_id=uuid4(), study_id=study.id, receipt={})]
    )
    await db_session.commit()

    await db_session.delete(study)
    await db_session.commit()

    assert await db_session.scalar(select(func.count()).select_from(StudyMessage)) == 0
    assert await db_session.scalar(select(func.count()).select_from(CanvasBlock)) == 0
    assert await db_session.scalar(select(func.count()).select_from(Run)) == 0
    assert await db_session.scalar(select(func.count()).select_from(RunEvent)) == 0
    await db_session.refresh(plan)
    assert plan.origin_study_id is None
