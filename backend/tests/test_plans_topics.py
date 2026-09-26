import asyncio
import json
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest
from httpx import AsyncClient
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.agents.planner.schemas import PlanDraft, PlanDraftItem
from app.agents.tutor.prompts import TUTOR_SYSTEM_PROMPT
from app.canvas.models import CanvasBlock
from app.core.exceptions import ConflictError
from app.core.models import User
from app.core.wake_channel import InMemoryStudyEventBus
from app.plans.models import Plan, PlanItemCoverage, PlanVersion
from app.plans.schemas import TopicCreateRequest
from app.plans.service import CoverageService, PlanService
from app.runs.executor import FakeRunExecutor
from app.runs.lifecycle import RunLifecycle
from app.runs.live_chat import LiveChatHub
from app.runs.models import Run, RunEvent
from app.runs.schemas import SendMessageCommand
from app.runs.tasks import RunControl
from app.sources.models import Source, SourcePage
from app.sources.service import SourceService, remove_source_from_study
from app.sources.storage import AssetStorage
from app.studies.models import Study, StudyMessage
from app.studies.projection import build_study_projection
from app.studies.service import get_study_restore
from app.topics.models import Topic
from app.topics.service import get_topic_dashboard


def session_factory(db_session: AsyncSession) -> async_sessionmaker[AsyncSession]:
    bind = db_session.bind
    assert bind is not None
    return async_sessionmaker(bind, expire_on_commit=False)


async def seed_study(db_session: AsyncSession) -> tuple[UUID, UUID]:
    user = User()
    db_session.add(user)
    await db_session.flush()
    study = Study(
        user_id=user.id,
        title="Plan study",
        language="en",
        canvas_version=0,
        last_activity_at=datetime.now(UTC),
    )
    db_session.add(study)
    await db_session.flush()
    user_id = user.id
    study_id = study.id
    await db_session.commit()
    return user_id, study_id


def draft(*, application_title: str = "Apply the model") -> PlanDraft:
    return PlanDraft(
        title="Transaction foundations",
        overview="Build a durable model before applying it.",
        items=(
            PlanDraftItem(
                item_key="foundation",
                title="Foundation",
                objective="Explain the durable-state model.",
                prerequisites=(),
                page_ranges=(),
            ),
            PlanDraftItem(
                item_key="application",
                title=application_title,
                objective="Apply the model to a representative transaction.",
                prerequisites=("foundation",),
                page_ranges=(),
            ),
        ),
    )


async def seed_turn(
    db_session: AsyncSession,
    *,
    study_id: UUID,
    content: str | None,
    seq: int,
) -> UUID:
    await db_session.execute(
        update(Run).where(Run.study_id == study_id, Run.status == "running").values(status="completed")
    )
    run = Run(
        study_id=study_id,
        run_seq=seq,
        trigger="message",
        status="running",
        model_messages=[],
        schema_version=1,
    )
    db_session.add(run)
    await db_session.flush()
    if content is not None:
        # Mirror the application clock used for learner messages so consent ordering is comparable.
        spoken_at = datetime.now(UTC)
        db_session.add(
            StudyMessage(
                study_id=study_id,
                seq=seq,
                run_id=run.id,
                role="user",
                content=content,
                created_at=spoken_at,
            )
        )
    run_id = run.id
    await db_session.commit()
    return run_id


async def proposed_plan(
    db_session: AsyncSession,
) -> tuple[UUID, UUID, PlanService, UUID, int]:
    user_id, study_id = await seed_study(db_session)
    service = PlanService(session_factory=session_factory(db_session), wake_channel=InMemoryStudyEventBus())
    plan_id = await service.create_draft(study_id=study_id, user_id=user_id)
    stored = await service.store_draft(
        study_id=study_id,
        user_id=user_id,
        plan_id=plan_id,
        expected_version=0,
        goal="Understand transactions",
        draft=draft(),
        source_ids=(),
    )
    return user_id, study_id, service, plan_id, stored.version


async def test_a_learner_accepts_a_plan_in_their_own_words(db_session: AsyncSession) -> None:
    _, study_id, service, plan_id, version = await proposed_plan(db_session)

    replies = ("yes", "ok", "sounds good", "go ahead", "sim", "pode ser", "bora", "perfeito")
    for seq, reply in enumerate(replies, start=1):
        run_id = await seed_turn(db_session, study_id=study_id, content=reply, seq=seq)
        assert (
            await service.missing_acceptance(
                study_id=study_id, run_id=run_id, plan_id=plan_id, version=version
            )
            is None
        ), reply


async def test_a_refusal_never_adopts_however_much_acceptance_vocabulary_it_carries(
    db_session: AsyncSession,
) -> None:
    _, study_id, service, plan_id, version = await proposed_plan(db_session)

    replies = ("I don't accept this, change item 3", "não aceito, muda o item 3", "no, change item 3")
    for seq, reply in enumerate(replies, start=1):
        run_id = await seed_turn(db_session, study_id=study_id, content=reply, seq=seq)
        assert (
            await service.missing_acceptance(
                study_id=study_id, run_id=run_id, plan_id=plan_id, version=version
            )
            == "refused"
        ), reply


async def test_acceptance_needs_a_learner_turn_answering_a_proposal_they_already_saw(
    db_session: AsyncSession,
) -> None:
    user_id, study_id, service, plan_id, version = await proposed_plan(db_session)

    silent_run_id = await seed_turn(db_session, study_id=study_id, content=None, seq=1)
    assert (
        await service.missing_acceptance(
            study_id=study_id, run_id=silent_run_id, plan_id=plan_id, version=version
        )
        == "no_learner_message"
    )

    run_id = await seed_turn(db_session, study_id=study_id, content="yes, and drop item 2", seq=2)
    revised = await service.store_draft(
        study_id=study_id,
        user_id=user_id,
        plan_id=plan_id,
        expected_version=version,
        goal="Understand transactions",
        draft=draft(application_title="Apply the model safely"),
        source_ids=(),
    )

    assert (
        await service.missing_acceptance(
            study_id=study_id, run_id=run_id, plan_id=plan_id, version=revised.version
        )
        == "unseen_proposal"
    )
    assert (
        await service.missing_acceptance(study_id=study_id, run_id=run_id, plan_id=plan_id, version=version)
        is None
    )


async def test_topic_intent_does_not_require_the_learner_to_say_the_word_topic(
    db_session: AsyncSession,
) -> None:
    _, study_id = await seed_study(db_session)
    service = PlanService(session_factory=session_factory(db_session), wake_channel=InMemoryStudyEventBus())

    for seq, reply in enumerate(("make me a place to keep this", "crie um lugar pra guardar isso"), start=1):
        run_id = await seed_turn(db_session, study_id=study_id, content=reply, seq=seq)
        assert await service.missing_topic_intent(study_id=study_id, run_id=run_id) is None, reply

    refused_run_id = await seed_turn(db_session, study_id=study_id, content="no, leave it here", seq=3)
    assert await service.missing_topic_intent(study_id=study_id, run_id=refused_run_id) == "refused"

    silent_run_id = await seed_turn(db_session, study_id=study_id, content=None, seq=4)
    assert await service.missing_topic_intent(study_id=study_id, run_id=silent_run_id) == "no_learner_message"


async def test_revision_preserves_identity_while_dashboard_and_projection_pin_accepted_version(
    db_session: AsyncSession,
) -> None:
    user_id, study_id = await seed_study(db_session)
    factory = session_factory(db_session)
    service = PlanService(session_factory=factory, wake_channel=InMemoryStudyEventBus())
    plan_id = await service.create_draft(study_id=study_id, user_id=user_id)
    first = await service.store_draft(
        study_id=study_id,
        user_id=user_id,
        plan_id=plan_id,
        expected_version=0,
        goal="Understand transactions",
        draft=draft(),
        source_ids=(),
        constraints=("Keep examples within transactional databases.",),
    )
    adoption = await service.adopt(
        study_id=study_id,
        user_id=user_id,
        plan_id=plan_id,
        version=first.version,
        topic_id=None,
        new_topic=TopicCreateRequest(name="Transactions", goal="Understand transactions"),
        plan_item_id=first.snapshot.items[0].plan_item_id,
    )
    async with factory() as session, session.begin():
        coverage = await session.get(PlanItemCoverage, first.snapshot.items[0].plan_item_id)
        assert coverage is not None
        coverage.state = "covered"
    second = await service.store_draft(
        study_id=study_id,
        user_id=user_id,
        plan_id=plan_id,
        expected_version=first.version,
        goal="Understand transactions",
        draft=draft(application_title="Apply the model safely"),
        source_ids=(),
    )
    assert second.snapshot.items[0].plan_item_id == first.snapshot.items[0].plan_item_id

    with pytest.raises(ConflictError, match="stale"):
        await service.store_draft(
            study_id=study_id,
            user_id=user_id,
            plan_id=plan_id,
            expected_version=first.version,
            goal="Understand transactions",
            draft=draft(),
            source_ids=(),
        )

    async with factory() as session, session.begin():
        run = Run(
            study_id=study_id,
            run_seq=1,
            trigger="lesson_start",
            status="running",
            model_messages=[],
            schema_version=1,
        )
        session.add(run)
        await session.flush()
        run_id = run.id
    async with factory() as session:
        dashboard = await get_topic_dashboard(session=session, user_id=user_id, topic_id=adoption.topic_id)
        projection = await build_study_projection(
            session,
            run_id=run_id,
            system_prompt=TUTOR_SYSTEM_PROMPT,
        )
        coverage = await session.get(PlanItemCoverage, first.snapshot.items[0].plan_item_id)

    assert dashboard.accepted_plan is not None
    assert dashboard.accepted_plan.version == first.version
    assert dashboard.accepted_plan.items[1].title == "Apply the model"
    assert projection is not None
    assert projection.snapshot.topic is not None
    assert projection.snapshot.topic.plan is not None
    assert projection.snapshot.topic.plan.version == first.version
    assert projection.snapshot.topic.plan.constraints == first.snapshot.constraints
    assert projection.snapshot.topic.current_assignment is not None
    assert projection.snapshot.topic.current_assignment.plan_item_id == first.snapshot.items[0].plan_item_id
    assert coverage is not None
    assert coverage.state == "covered"

    retry = await service.adopt(
        study_id=study_id,
        user_id=user_id,
        plan_id=plan_id,
        version=first.version,
        topic_id=None,
        new_topic=None,
        plan_item_id=None,
    )
    assert retry == adoption


async def test_coverage_rejects_an_item_other_than_the_studys_assignment(
    db_session: AsyncSession,
) -> None:
    user_id, study_id = await seed_study(db_session)
    factory = session_factory(db_session)
    wake_channel = InMemoryStudyEventBus()
    plans = PlanService(session_factory=factory, wake_channel=wake_channel)
    plan_id = await plans.create_draft(study_id=study_id, user_id=user_id)
    stored = await plans.store_draft(
        study_id=study_id,
        user_id=user_id,
        plan_id=plan_id,
        expected_version=0,
        goal="Understand transactions",
        draft=draft(),
        source_ids=(),
    )
    assigned, other = stored.snapshot.items
    await plans.adopt(
        study_id=study_id,
        user_id=user_id,
        plan_id=plan_id,
        version=stored.version,
        topic_id=None,
        new_topic=TopicCreateRequest(name="Transactions", goal="Understand transactions"),
        plan_item_id=assigned.plan_item_id,
    )
    async with factory() as session, session.begin():
        run = Run(
            study_id=study_id,
            run_seq=1,
            trigger="message",
            status="running",
            model_messages=[],
            schema_version=1,
        )
        session.add(run)
        await session.flush()
        run_id = run.id

    coverage = CoverageService(session_factory=factory, wake_channel=wake_channel)
    for disallowed_id in (other.plan_item_id, uuid4()):
        with pytest.raises(ConflictError, match="assigned plan item"):
            await coverage.mark_coverage(
                study_id=study_id,
                user_id=user_id,
                run_id=run_id,
                plan_item_id=disallowed_id,
                state="covered",
                evidence="A different item was taught.",
            )

    async with factory() as session:
        unchanged = await session.get(PlanItemCoverage, other.plan_item_id)
    assert unchanged is None


async def test_adoption_rolls_back_topic_study_coverage_and_source_on_fault(
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    user_id, study_id = await seed_study(db_session)
    source = Source(
        user_id=user_id,
        study_id=study_id,
        filename="deck.pdf",
        storage_key="deck.pdf",
        mime="application/pdf",
        bytes=1,
        content_hash="deck",
        status="ready",
        page_count=1,
    )
    db_session.add(source)
    await db_session.commit()
    source_id = source.id
    factory = session_factory(db_session)
    service = PlanService(session_factory=factory, wake_channel=InMemoryStudyEventBus())
    plan_id = await service.create_draft(study_id=study_id, user_id=user_id)
    stored = await service.store_draft(
        study_id=study_id,
        user_id=user_id,
        plan_id=plan_id,
        expected_version=0,
        goal="Understand transactions",
        draft=draft(),
        source_ids=(),
    )

    async def fail_after_promotion(*_: object, **__: object) -> int:
        raise RuntimeError("fault after source promotion")

    monkeypatch.setattr("app.plans.service.next_event_seq", fail_after_promotion)
    with pytest.raises(RuntimeError, match="fault after source promotion"):
        await service.adopt(
            study_id=study_id,
            user_id=user_id,
            plan_id=plan_id,
            version=stored.version,
            topic_id=None,
            new_topic=TopicCreateRequest(name="Transactions", goal="Understand transactions"),
            plan_item_id=stored.snapshot.items[0].plan_item_id,
        )

    async with factory() as session:
        study = await session.get(Study, study_id)
        plan = await session.get(Plan, plan_id)
        promoted_source = await session.get(Source, source_id)
        topic_count = await session.scalar(select(func.count()).select_from(Topic))
        coverage_count = await session.scalar(select(func.count()).select_from(PlanItemCoverage))

    assert study is not None
    assert plan is not None
    assert promoted_source is not None
    assert study.topic_id is None
    assert plan.status == "draft"
    assert plan.topic_id is None
    assert promoted_source.study_id == study_id
    assert promoted_source.topic_id is None
    assert topic_count == 0
    assert coverage_count == 0


async def test_adoption_promotes_all_active_sources_and_future_lessons_keep_the_scope(
    db_session: AsyncSession,
    tmp_path,
) -> None:
    user_id, study_id = await seed_study(db_session)
    now = datetime.now(UTC)
    sources = [
        Source(
            user_id=user_id,
            study_id=study_id,
            filename=f"deck-{index}.pdf",
            storage_key=f"deck-{index}.pdf",
            mime="application/pdf",
            bytes=1,
            content_hash=f"deck-{index}",
            status="ready",
            page_count=1,
            deleted_at=now if index == 3 else None,
            created_at=now + timedelta(microseconds=index),
        )
        for index in range(1, 4)
    ]
    db_session.add_all(sources)
    await db_session.flush()
    db_session.add_all(
        SourcePage(
            source_id=source.id,
            number=1,
            title=None,
            text=f"Grounding from {source.filename}",
            notes=None,
            token_count=8,
        )
        for source in sources
    )
    first_id, second_id, deleted_id = (source.id for source in sources)
    await db_session.commit()
    factory = session_factory(db_session)
    bus = InMemoryStudyEventBus()
    service = PlanService(session_factory=factory, wake_channel=bus)
    plan_id = await service.create_draft(study_id=study_id, user_id=user_id)
    stored = await service.store_draft(
        study_id=study_id,
        user_id=user_id,
        plan_id=plan_id,
        expected_version=0,
        goal="Understand transactions",
        draft=draft(),
        source_ids=(first_id, second_id),
    )
    async with factory() as session:
        snapshot_before = await session.scalar(
            select(PlanVersion.snapshot).where(
                PlanVersion.plan_id == plan_id,
                PlanVersion.version == stored.version,
            )
        )

    adoption = await service.adopt(
        study_id=study_id,
        user_id=user_id,
        plan_id=plan_id,
        version=stored.version,
        topic_id=None,
        new_topic=TopicCreateRequest(name="Transactions", goal="Understand transactions"),
        plan_item_id=None,
    )
    restore = await get_study_restore(
        session_factory=factory,
        live_chat=LiveChatHub(),
        user_id=user_id,
        study_id=study_id,
    )
    assert [source.id for source in restore.sources] == [first_id, second_id]
    assert {source.scope for source in restore.sources} == {"topic"}

    launch = await service.start_lesson(
        user_id=user_id,
        topic_id=adoption.topic_id,
        plan_item_id=stored.snapshot.items[0].plan_item_id,
        client_request_id=uuid4(),
    )
    source_service = SourceService(
        session_factory=factory,
        storage=AssetStorage(str(tmp_path)),
        grounding_token_budget=12_000,
    )
    pack = await source_service.grounding_pack(study_id=launch.study_id)
    assert [page.source_id for page in pack.pages] == [first_id, second_id]
    async with factory() as session:
        projection = await build_study_projection(
            session,
            run_id=launch.run_id,
            system_prompt=TUTOR_SYSTEM_PROMPT,
        )
    assert projection is not None
    assert [source.id for source in projection.snapshot.source_manifest] == [first_id, second_id]

    removed = await remove_source_from_study(
        session_factory=factory,
        wake_channel=bus,
        user_id=user_id,
        study_id=launch.study_id,
        source_id=first_id,
    )
    assert removed.scope == "topic"
    remaining_pack = await source_service.grounding_pack(study_id=launch.study_id)
    assert [page.source_id for page in remaining_pack.pages] == [second_id]
    async with factory() as session:
        remaining_projection = await build_study_projection(
            session,
            run_id=launch.run_id,
            system_prompt=TUTOR_SYSTEM_PROMPT,
        )
    assert remaining_projection is not None
    assert [source.id for source in remaining_projection.snapshot.source_manifest] == [second_id]

    async with factory() as session:
        first = await session.get(Source, first_id)
        second = await session.get(Source, second_id)
        deleted = await session.get(Source, deleted_id)
        snapshot_after = await session.scalar(
            select(PlanVersion.snapshot).where(
                PlanVersion.plan_id == plan_id,
                PlanVersion.version == stored.version,
            )
        )
    assert first is not None and first.topic_id == adoption.topic_id and first.deleted_at is not None
    assert second is not None and second.topic_id == adoption.topic_id and second.deleted_at is None
    assert deleted is not None and deleted.study_id == study_id and deleted.topic_id is None
    assert snapshot_after == snapshot_before


async def test_start_lesson_creates_a_fresh_assigned_study_and_is_idempotent(
    db_session: AsyncSession,
) -> None:
    user_id, study_id = await seed_study(db_session)
    factory = session_factory(db_session)
    service = PlanService(session_factory=factory, wake_channel=InMemoryStudyEventBus())
    plan_id = await service.create_draft(study_id=study_id, user_id=user_id)
    stored = await service.store_draft(
        study_id=study_id,
        user_id=user_id,
        plan_id=plan_id,
        expected_version=0,
        goal="Understand transactions",
        draft=draft(),
        source_ids=(),
    )
    adoption = await service.adopt(
        study_id=study_id,
        user_id=user_id,
        plan_id=plan_id,
        version=stored.version,
        topic_id=None,
        new_topic=None,
        plan_item_id=None,
    )
    request_id = uuid4()
    launch = await service.start_lesson(
        user_id=user_id,
        topic_id=adoption.topic_id,
        plan_item_id=stored.snapshot.items[1].plan_item_id,
        client_request_id=request_id,
    )
    retry = await service.start_lesson(
        user_id=user_id,
        topic_id=adoption.topic_id,
        plan_item_id=stored.snapshot.items[1].plan_item_id,
        client_request_id=request_id,
    )

    async with factory() as session:
        lesson = await session.get(Study, launch.study_id)
        coverage = await session.get(PlanItemCoverage, stored.snapshot.items[1].plan_item_id)
        projection = await build_study_projection(
            session,
            run_id=launch.run_id,
            system_prompt=TUTOR_SYSTEM_PROMPT,
        )

    launched_item = stored.snapshot.items[1]
    key_cased = launched_item.item_key.replace("_", " ").title()
    assert launch == retry
    assert launch.study_id != study_id
    assert lesson is not None
    assert lesson.plan_item_id == launched_item.plan_item_id
    assert lesson.title == launched_item.title
    assert lesson.title != key_cased, "the study name is the plan title, not a title-cased item_key"
    assert coverage is not None
    assert coverage.state == "in_progress"
    assert projection is not None
    assert projection.snapshot.topic is not None
    assert projection.snapshot.topic.current_assignment is not None
    assert projection.snapshot.topic.current_assignment.plan_item_id == lesson.plan_item_id


async def test_dashboard_marks_an_unfilled_lesson_as_having_no_canvas(
    db_session: AsyncSession,
) -> None:
    user_id, study_id = await seed_study(db_session)
    factory = session_factory(db_session)
    service = PlanService(session_factory=factory, wake_channel=InMemoryStudyEventBus())
    plan_id = await service.create_draft(study_id=study_id, user_id=user_id)
    stored = await service.store_draft(
        study_id=study_id,
        user_id=user_id,
        plan_id=plan_id,
        expected_version=0,
        goal="Understand transactions",
        draft=draft(),
        source_ids=(),
    )
    adoption = await service.adopt(
        study_id=study_id,
        user_id=user_id,
        plan_id=plan_id,
        version=stored.version,
        topic_id=None,
        new_topic=None,
        plan_item_id=None,
    )
    launch = await service.start_lesson(
        user_id=user_id,
        topic_id=adoption.topic_id,
        plan_item_id=stored.snapshot.items[0].plan_item_id,
        client_request_id=uuid4(),
    )

    async with factory() as session:
        dashboard = await get_topic_dashboard(session=session, user_id=user_id, topic_id=adoption.topic_id)

    assert dashboard.accepted_plan is not None
    assigned = next(
        item for item in dashboard.accepted_plan.items if item.id == stored.snapshot.items[0].plan_item_id
    )
    assert assigned.study_id == launch.study_id
    assert assigned.has_canvas is False
    assert dashboard.next_plan_item_id == assigned.id

    async with factory() as session, session.begin():
        lesson = await session.get(Study, launch.study_id)
        assert lesson is not None
        lesson.canvas_version = 1

    async with factory() as session:
        taught = await get_topic_dashboard(session=session, user_id=user_id, topic_id=adoption.topic_id)

    assert taught.accepted_plan is not None
    taught_item = next(
        item for item in taught.accepted_plan.items if item.id == stored.snapshot.items[0].plan_item_id
    )
    assert taught_item.study_id == launch.study_id
    assert taught_item.has_canvas is True


async def test_dashboard_points_a_covered_item_at_the_taught_study_not_an_empty_twin(
    db_session: AsyncSession,
) -> None:
    user_id, study_id = await seed_study(db_session)
    factory = session_factory(db_session)
    service = PlanService(session_factory=factory, wake_channel=InMemoryStudyEventBus())
    plan_id = await service.create_draft(study_id=study_id, user_id=user_id)
    stored = await service.store_draft(
        study_id=study_id,
        user_id=user_id,
        plan_id=plan_id,
        expected_version=0,
        goal="Understand transactions",
        draft=draft(),
        source_ids=(),
    )
    adoption = await service.adopt(
        study_id=study_id,
        user_id=user_id,
        plan_id=plan_id,
        version=stored.version,
        topic_id=None,
        new_topic=None,
        plan_item_id=None,
    )
    item_id = stored.snapshot.items[0].plan_item_id
    taught = await service.start_lesson(
        user_id=user_id,
        topic_id=adoption.topic_id,
        plan_item_id=item_id,
        client_request_id=uuid4(),
    )
    async with factory() as session, session.begin():
        lesson = await session.get(Study, taught.study_id)
        assert lesson is not None
        lesson.canvas_version = 1
        coverage = await session.get(PlanItemCoverage, item_id)
        assert coverage is not None
        coverage.state = "covered"
    empty = await service.start_lesson(
        user_id=user_id,
        topic_id=adoption.topic_id,
        plan_item_id=item_id,
        client_request_id=uuid4(),
    )
    async with factory() as session, session.begin():
        coverage = await session.get(PlanItemCoverage, item_id)
        assert coverage is not None
        coverage.state = "covered"

    async with factory() as session:
        dashboard = await get_topic_dashboard(session=session, user_id=user_id, topic_id=adoption.topic_id)
        assigned = (
            await session.scalars(
                select(Study).where(Study.plan_item_id == item_id, Study.deleted_at.is_(None))
            )
        ).all()
    restore = await get_study_restore(
        session_factory=factory,
        live_chat=LiveChatHub(),
        user_id=user_id,
        study_id=taught.study_id,
    )

    assert empty.study_id != taught.study_id
    assert len(assigned) == 2
    assert dashboard.accepted_plan is not None
    covered = next(item for item in dashboard.accepted_plan.items if item.id == item_id)
    assert covered.state == "covered"
    assert covered.study_id == taught.study_id
    assert covered.has_canvas is True
    assert restore.topic is not None
    assert restore.topic.current_item_covered is True


async def test_start_lesson_reuses_an_empty_assigned_study(db_session: AsyncSession) -> None:
    user_id, study_id = await seed_study(db_session)
    factory = session_factory(db_session)
    service = PlanService(session_factory=factory, wake_channel=InMemoryStudyEventBus())
    plan_id = await service.create_draft(study_id=study_id, user_id=user_id)
    stored = await service.store_draft(
        study_id=study_id,
        user_id=user_id,
        plan_id=plan_id,
        expected_version=0,
        goal="Understand transactions",
        draft=draft(),
        source_ids=(),
    )
    adoption = await service.adopt(
        study_id=study_id,
        user_id=user_id,
        plan_id=plan_id,
        version=stored.version,
        topic_id=None,
        new_topic=None,
        plan_item_id=None,
    )
    launched_item = stored.snapshot.items[1]
    item_id = launched_item.plan_item_id
    key_cased = launched_item.item_key.replace("_", " ").title()
    first_request_id = uuid4()
    first = await service.start_lesson(
        user_id=user_id,
        topic_id=adoption.topic_id,
        plan_item_id=item_id,
        client_request_id=first_request_id,
    )
    async with factory() as session, session.begin():
        run = await session.get(Run, first.run_id)
        assert run is not None
        run.status = "completed"
        lesson = await session.get(Study, first.study_id)
        assert lesson is not None
        assert lesson.canvas_version == 0
        # Continue on an unfilled lesson reuses this row; the name must become the plan title.
        lesson.title = key_cased
    second_request_id = uuid4()
    second = await service.start_lesson(
        user_id=user_id,
        topic_id=adoption.topic_id,
        plan_item_id=item_id,
        client_request_id=second_request_id,
    )
    retry_while_empty = await service.start_lesson(
        user_id=user_id,
        topic_id=adoption.topic_id,
        plan_item_id=item_id,
        client_request_id=second_request_id,
    )
    async with factory() as session, session.begin():
        run = await session.get(Run, second.run_id)
        assert run is not None
        run.status = "completed"
    retry_after_completion = await service.start_lesson(
        user_id=user_id,
        topic_id=adoption.topic_id,
        plan_item_id=item_id,
        client_request_id=second_request_id,
    )
    async with factory() as session, session.begin():
        lesson = await session.get(Study, first.study_id)
        assert lesson is not None
        lesson.canvas_version = 1
    retry_after_progress = await service.start_lesson(
        user_id=user_id,
        topic_id=adoption.topic_id,
        plan_item_id=item_id,
        client_request_id=second_request_id,
    )
    first_retry = await service.start_lesson(
        user_id=user_id,
        topic_id=adoption.topic_id,
        plan_item_id=item_id,
        client_request_id=first_request_id,
    )

    async with factory() as session:
        assigned = (await session.scalars(select(Study).where(Study.plan_item_id == item_id))).all()
        follow_on = await session.get(Run, second.run_id)
        runs = (await session.scalars(select(Run).where(Run.study_id == first.study_id))).all()
        events = (await session.scalars(select(RunEvent).where(RunEvent.study_id == first.study_id))).all()

    assert second.study_id == first.study_id
    assert second.run_id != first.run_id
    assert retry_while_empty == retry_after_completion == retry_after_progress == second
    assert first_retry == first
    assert len(assigned) == 1
    assert len(runs) == 2
    assert len(events) == 3
    assert assigned[0].title == launched_item.title
    assert assigned[0].title != key_cased
    assert follow_on is not None
    assert follow_on.study_id == first.study_id
    assert follow_on.trigger == "lesson_start"
    assert follow_on.status == "completed"


async def test_reused_lesson_keeps_topic_study_creation_receipt(db_session: AsyncSession) -> None:
    user_id, study_id = await seed_study(db_session)
    factory = session_factory(db_session)
    service = PlanService(session_factory=factory, wake_channel=InMemoryStudyEventBus())
    plan_id = await service.create_draft(study_id=study_id, user_id=user_id)
    stored = await service.store_draft(
        study_id=study_id,
        user_id=user_id,
        plan_id=plan_id,
        expected_version=0,
        goal="Understand transactions",
        draft=draft(),
        source_ids=(),
    )
    adoption = await service.adopt(
        study_id=study_id,
        user_id=user_id,
        plan_id=plan_id,
        version=stored.version,
        topic_id=None,
        new_topic=None,
        plan_item_id=None,
    )
    create_request_id = uuid4()
    created = await service.create_topic_study(
        user_id=user_id,
        topic_id=adoption.topic_id,
        client_request_id=create_request_id,
    )
    item_id = stored.snapshot.items[0].plan_item_id
    async with factory() as session, session.begin():
        assigned = await session.get(Study, created.study_id)
        assert assigned is not None
        assigned.plan_item_id = item_id

    launch_request_id = uuid4()
    launch = await service.start_lesson(
        user_id=user_id,
        topic_id=adoption.topic_id,
        plan_item_id=item_id,
        client_request_id=launch_request_id,
    )
    created_retry = await service.create_topic_study(
        user_id=user_id,
        topic_id=adoption.topic_id,
        client_request_id=create_request_id,
    )
    launch_retry = await service.start_lesson(
        user_id=user_id,
        topic_id=adoption.topic_id,
        plan_item_id=item_id,
        client_request_id=launch_request_id,
    )
    with pytest.raises(ConflictError, match="client_request_id"):
        await service.create_topic_study(
            user_id=user_id,
            topic_id=adoption.topic_id,
            client_request_id=launch_request_id,
        )
    async with factory() as session, session.begin():
        other_topic = Topic(user_id=user_id, name="Other topic", goal="Unrelated goal")
        session.add(other_topic)
        await session.flush()
        other_topic_id = other_topic.id
    with pytest.raises(ConflictError, match="client_request_id"):
        await service.start_lesson(
            user_id=user_id,
            topic_id=other_topic_id,
            plan_item_id=None,
            client_request_id=launch_request_id,
        )
    concurrent_request_id = uuid4()
    results = await asyncio.gather(
        service.start_lesson(
            user_id=user_id,
            topic_id=adoption.topic_id,
            plan_item_id=item_id,
            client_request_id=concurrent_request_id,
        ),
        service.create_topic_study(
            user_id=user_id,
            topic_id=other_topic_id,
            client_request_id=concurrent_request_id,
        ),
        return_exceptions=True,
    )
    async with factory() as session:
        assigned = await session.get(Study, created.study_id)

    assert sum(isinstance(result, ConflictError) for result in results) == 1
    assert sum(isinstance(result, BaseException) for result in results) == 1
    assert launch.study_id == created.study_id
    assert launch_retry == launch
    assert created_retry == created
    assert assigned is not None and assigned.client_request_id == create_request_id


async def test_start_lesson_of_this_studys_own_lesson_does_not_mint(db_session: AsyncSession) -> None:
    user_id, study_id = await seed_study(db_session)
    factory = session_factory(db_session)
    service = PlanService(session_factory=factory, wake_channel=InMemoryStudyEventBus())
    plan_id = await service.create_draft(study_id=study_id, user_id=user_id)
    stored = await service.store_draft(
        study_id=study_id,
        user_id=user_id,
        plan_id=plan_id,
        expected_version=0,
        goal="Understand transactions",
        draft=draft(),
        source_ids=(),
    )
    adoption = await service.adopt(
        study_id=study_id,
        user_id=user_id,
        plan_id=plan_id,
        version=stored.version,
        topic_id=None,
        new_topic=None,
        plan_item_id=None,
    )
    item_id = stored.snapshot.items[0].plan_item_id
    first = await service.start_lesson(
        user_id=user_id,
        topic_id=adoption.topic_id,
        plan_item_id=item_id,
        client_request_id=uuid4(),
        study_id=study_id,
    )
    assert first.study_id != study_id
    async with factory() as session, session.begin():
        run = await session.get(Run, first.run_id)
        assert run is not None
        run.status = "completed"
    empty_again = await service.start_lesson(
        user_id=user_id,
        topic_id=adoption.topic_id,
        plan_item_id=item_id,
        client_request_id=uuid4(),
        study_id=first.study_id,
    )
    async with factory() as session, session.begin():
        lesson = await session.get(Study, first.study_id)
        assert lesson is not None
        lesson.canvas_version = 1
    same_item = await service.start_lesson(
        user_id=user_id,
        topic_id=adoption.topic_id,
        plan_item_id=item_id,
        client_request_id=uuid4(),
        study_id=first.study_id,
    )
    continued = await service.start_lesson(
        user_id=user_id,
        topic_id=adoption.topic_id,
        plan_item_id=None,
        client_request_id=uuid4(),
        study_id=first.study_id,
    )
    other = await service.start_lesson(
        user_id=user_id,
        topic_id=adoption.topic_id,
        plan_item_id=stored.snapshot.items[1].plan_item_id,
        client_request_id=uuid4(),
        study_id=first.study_id,
    )

    async with factory() as session:
        assigned = (await session.scalars(select(Study).where(Study.plan_item_id == item_id))).all()
        lesson_starts = (
            await session.scalars(
                select(Run).where(Run.study_id == first.study_id, Run.trigger == "lesson_start")
            )
        ).all()

    assert same_item.study_id == first.study_id
    assert continued.study_id == first.study_id
    assert empty_again.study_id == first.study_id
    assert empty_again.run_id == first.run_id
    assert same_item.run_id == first.run_id
    assert continued.run_id == first.run_id
    assert other.study_id != first.study_id
    assert len(assigned) == 1
    assert len(lesson_starts) == 1


async def test_start_lesson_leaves_a_door_on_the_origin_study(db_session: AsyncSession) -> None:
    user_id, study_id = await seed_study(db_session)
    factory = session_factory(db_session)
    service = PlanService(session_factory=factory, wake_channel=InMemoryStudyEventBus())
    plan_id = await service.create_draft(study_id=study_id, user_id=user_id)
    stored = await service.store_draft(
        study_id=study_id,
        user_id=user_id,
        plan_id=plan_id,
        expected_version=0,
        goal="Understand transactions",
        draft=draft(),
        source_ids=(),
    )
    adoption = await service.adopt(
        study_id=study_id,
        user_id=user_id,
        plan_id=plan_id,
        version=stored.version,
        topic_id=None,
        new_topic=None,
        plan_item_id=None,
    )
    first = await service.start_lesson(
        user_id=user_id,
        topic_id=adoption.topic_id,
        plan_item_id=stored.snapshot.items[0].plan_item_id,
        client_request_id=uuid4(),
    )
    launch = await service.start_lesson(
        user_id=user_id,
        topic_id=adoption.topic_id,
        plan_item_id=stored.snapshot.items[1].plan_item_id,
        client_request_id=uuid4(),
    )

    restore = await get_study_restore(
        session_factory=factory,
        live_chat=LiveChatHub(),
        user_id=user_id,
        study_id=study_id,
    )
    async with factory() as session:
        origin_kinds = (
            await session.scalars(
                select(RunEvent.kind).where(RunEvent.study_id == study_id).order_by(RunEvent.event_seq)
            )
        ).all()

    assert restore.action_chips, "start_lesson succeeded and left the origin study with no door"
    chip = restore.action_chips[0]
    assert chip.kind == "open_lesson"
    assert chip.target_id == launch.study_id
    assert chip.target_id != first.study_id
    assert "coverage.updated" in origin_kinds


async def test_adoption_rejects_a_second_accepted_plan_for_the_same_topic(
    db_session: AsyncSession,
) -> None:
    user_id, first_study_id = await seed_study(db_session)
    factory = session_factory(db_session)
    service = PlanService(session_factory=factory, wake_channel=InMemoryStudyEventBus())
    first_plan_id = await service.create_draft(study_id=first_study_id, user_id=user_id)
    first_plan = await service.store_draft(
        study_id=first_study_id,
        user_id=user_id,
        plan_id=first_plan_id,
        expected_version=0,
        goal="Understand transactions",
        draft=draft(),
        source_ids=(),
    )
    adopted = await service.adopt(
        study_id=first_study_id,
        user_id=user_id,
        plan_id=first_plan_id,
        version=first_plan.version,
        topic_id=None,
        new_topic=None,
        plan_item_id=None,
    )
    async with factory() as session, session.begin():
        second_study = Study(
            user_id=user_id,
            title="Second planning study",
            language="en",
            canvas_version=0,
            last_activity_at=datetime.now(UTC),
        )
        session.add(second_study)
        await session.flush()
        second_study_id = second_study.id
    second_plan_id = await service.create_draft(study_id=second_study_id, user_id=user_id)
    second_plan = await service.store_draft(
        study_id=second_study_id,
        user_id=user_id,
        plan_id=second_plan_id,
        expected_version=0,
        goal="Understand transactions",
        draft=draft(),
        source_ids=(),
    )

    with pytest.raises(ConflictError, match="accepted plan"):
        await service.adopt(
            study_id=second_study_id,
            user_id=user_id,
            plan_id=second_plan_id,
            version=second_plan.version,
            topic_id=adopted.topic_id,
            new_topic=None,
            plan_item_id=None,
        )


async def test_topic_creation_and_lesson_routes_are_idempotent(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    user = await db_session.scalar(select(User))
    assert user is not None
    user_id = user.id
    study = Study(
        user_id=user_id,
        title="Planning study",
        language="en",
        canvas_version=0,
        last_activity_at=datetime.now(UTC),
    )
    db_session.add(study)
    await db_session.flush()
    study_id = study.id
    await db_session.commit()
    factory = session_factory(db_session)
    service = PlanService(session_factory=factory, wake_channel=InMemoryStudyEventBus())
    empty_topic = await service.create_topic(
        study_id=study_id,
        user_id=user_id,
        request=TopicCreateRequest(name="Empty Topic", goal="Explore safely"),
    )
    study_request_id = uuid4()
    first_study = await client.post(
        f"/topics/{empty_topic.topic_id}/studies",
        json={"client_request_id": str(study_request_id)},
    )
    retry_study = await client.post(
        f"/topics/{empty_topic.topic_id}/studies",
        json={"client_request_id": str(study_request_id)},
    )
    assert first_study.status_code == 201
    assert retry_study.status_code == 201
    assert retry_study.json() == first_study.json()
    dashboard = await client.get(f"/topics/{empty_topic.topic_id}")
    assert dashboard.status_code == 200
    assert dashboard.json()["accepted_plan"] is None
    assert [entry["id"] for entry in dashboard.json()["studies"]] == [first_study.json()["study_id"]]

    plan_id = await service.create_draft(study_id=study_id, user_id=user_id)
    stored = await service.store_draft(
        study_id=study_id,
        user_id=user_id,
        plan_id=plan_id,
        expected_version=0,
        goal="Understand transactions",
        draft=draft(),
        source_ids=(),
    )
    accepted = await client.post(f"/plans/{plan_id}/accept", json={"version": stored.version})
    accepted_retry = await client.post(f"/plans/{plan_id}/accept", json={"version": stored.version})
    assert accepted.status_code == 200
    assert accepted_retry.json() == accepted.json()

    topic_id = accepted.json()["topic_id"]
    request_id = uuid4()
    lesson = await client.post(
        f"/topics/{topic_id}/lessons",
        json={
            "plan_item_id": str(stored.snapshot.items[0].plan_item_id),
            "client_request_id": str(request_id),
        },
    )
    lesson_retry = await client.post(
        f"/topics/{topic_id}/lessons",
        json={
            "plan_item_id": str(stored.snapshot.items[0].plan_item_id),
            "client_request_id": str(request_id),
        },
    )
    assert lesson.status_code == 201
    assert lesson_retry.json() == lesson.json()
    assert lesson.json()["study_id"] != str(study_id)


async def test_fake_deep_goal_flow_drafts_adopts_and_starts_a_fresh_lesson(
    db_session: AsyncSession,
) -> None:
    user = User()
    db_session.add(user)
    await db_session.flush()
    user_id = user.id
    await db_session.commit()
    factory = session_factory(db_session)
    lifecycle = RunLifecycle(
        session_factory=factory,
        wake_channel=InMemoryStudyEventBus(),
        live_chat=LiveChatHub(),
    )
    created = await lifecycle.create_study(user_id=user_id, message="I want to master LLMs")
    await lifecycle.execute_run(created.run_id, RunControl(), FakeRunExecutor(delay_seconds=0))

    async with factory() as session:
        plan = await session.scalar(select(Plan).where(Plan.origin_study_id == created.study_id))
        plan_block = await session.scalar(
            select(CanvasBlock).where(CanvasBlock.study_id == created.study_id, CanvasBlock.type == "plan")
        )
    assert plan is not None
    assert plan.latest_version == 1
    assert plan_block is not None
    assert plan_block.payload["status"] == "validated"

    accepted_turn = await lifecycle.send_message(
        user_id=user_id,
        study_id=created.study_id,
        command=SendMessageCommand(content="I accept this plan.", client_message_id=uuid4()),
    )
    await lifecycle.execute_run(accepted_turn.receipt.run_id, RunControl(), FakeRunExecutor(delay_seconds=0))

    async with factory() as session:
        planning_study = await session.get(Study, created.study_id)
    assert planning_study is not None
    assert planning_study.topic_id is not None

    lesson_turn = await lifecycle.send_message(
        user_id=user_id,
        study_id=created.study_id,
        command=SendMessageCommand(content="Start the first lesson.", client_message_id=uuid4()),
    )
    launched = (
        await lifecycle.execute_run(
            lesson_turn.receipt.run_id,
            RunControl(),
            FakeRunExecutor(delay_seconds=0),
        )
    ).run_ids
    assert len(launched) == 1

    async with factory() as session:
        lesson_run = await session.get(Run, launched[0])
        assert lesson_run is not None
        lesson = await session.get(Study, lesson_run.study_id)
        projection = await build_study_projection(
            session,
            run_id=lesson_run.id,
            system_prompt=TUTOR_SYSTEM_PROMPT,
        )
    assert lesson is not None
    assert lesson.id != created.study_id
    assert lesson.plan_item_id is not None
    assert projection is not None
    assert projection.snapshot.topic is not None
    assert projection.snapshot.topic.current_assignment is not None
    assert projection.snapshot.topic.current_assignment.plan_item_id == lesson.plan_item_id


async def test_fake_lesson_start_teaches_the_named_plan_item(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    item_title = "Write skew under snapshot isolation"
    item_objective = "Show a history snapshot isolation accepts that serializable rejects."
    user = await db_session.scalar(select(User))
    assert user is not None
    user_id = user.id
    study = Study(
        user_id=user_id,
        title="Planning study",
        language="en",
        canvas_version=0,
        last_activity_at=datetime.now(UTC),
    )
    db_session.add(study)
    await db_session.flush()
    origin_id = study.id
    await db_session.commit()
    factory = session_factory(db_session)
    service = PlanService(session_factory=factory, wake_channel=InMemoryStudyEventBus())
    plan_id = await service.create_draft(study_id=origin_id, user_id=user_id)
    stored = await service.store_draft(
        study_id=origin_id,
        user_id=user_id,
        plan_id=plan_id,
        expected_version=0,
        goal="Understand isolation",
        draft=PlanDraft(
            title="Isolation as a trade",
            overview="Treat isolation as a costed choice, not a ladder.",
            items=(
                PlanDraftItem(
                    item_key="write_skew",
                    title=item_title,
                    objective=item_objective,
                    prerequisites=(),
                    page_ranges=(),
                ),
                PlanDraftItem(
                    item_key="application",
                    title="Apply the model",
                    objective="Apply the model to a representative transaction.",
                    prerequisites=("write_skew",),
                    page_ranges=(),
                ),
            ),
        ),
        source_ids=(),
    )
    accepted = await client.post(f"/plans/{plan_id}/accept", json={"version": stored.version})
    assert accepted.status_code == 200
    lesson = await client.post(
        f"/topics/{accepted.json()['topic_id']}/lessons",
        json={
            "plan_item_id": str(stored.snapshot.items[0].plan_item_id),
            "client_request_id": str(uuid4()),
        },
    )
    assert lesson.status_code == 201
    study_id = lesson.json()["study_id"]
    restore = None
    for _ in range(400):
        restore = (await client.get(f"/studies/{study_id}")).json()
        if restore["blocks"] and restore["active_run"] is None:
            break
        await asyncio.sleep(0.02)
    else:
        raise AssertionError("lesson_start did not finish a canvas")
    blob = json.dumps(restore["blocks"])
    assert item_title in blob
    assert item_objective in blob
    assert "A clear starting point" not in blob
    assert "A mental model is useful when it predicts what happens next." not in blob
