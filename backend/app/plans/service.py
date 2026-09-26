import re
from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.agents.planner.schemas import PlanDraft
from app.canvas.schemas import PlanBlock, PlanBlockChange, PlanBlockItem
from app.core.exceptions import ConflictError, NotFoundError
from app.core.wake_channel import StudyWakeChannel
from app.plans.models import LessonLaunchReceipt, Plan, PlanItem, PlanItemCoverage, PlanVersion
from app.plans.schemas import (
    AdoptionReceipt,
    CoverageReceipt,
    CoverageState,
    LessonLaunch,
    MissingConsent,
    PlanSnapshot,
    PlanSnapshotItem,
    TopicCreateRequest,
    TopicReceipt,
    TopicStudyReceipt,
)
from app.runs.models import Run, RunEvent
from app.runs.support import lock_owned_study, next_event_seq, next_run_seq, run_started_payload
from app.sources.models import Source
from app.studies.models import UNDETERMINED_LANGUAGE, UNTITLED_STUDY_TITLE, Study, StudyMessage
from app.topics.models import Topic

# Read the learner's reply for refusal, never for assent. An assent lexicon cannot hold "yes", "ok",
# "bora" and "perfeito" across the languages the Tutor teaches in, and its false negatives never
# clear: asking a learner who already agreed to agree again returns the same unlisted word. Refusal
# is the tractable half, and it is kept to the unmistakable cases: a bare refusal standing as its own
# opening clause, or a negated acceptance verb. "no problem, go ahead" is an assent and must survive,
# so an opening "no" only counts when nothing rides on it. Reading the rest of the reply is the
# Tutor's job, not this gate's.
_REFUSAL = re.compile(
    r"^(no|nope|nah|n[ãa]o|negativo)\s*([,.!;]|$)"
    r"|\b(don'?t|do not|won'?t|will not|not|never) (accept|accepting|adopt|adopting|approve|approving)\b"
    r"|\bn[ãa]o (aceito|aceita|aceitar|adote|adoto|adotar|aprovo|aprovar)\b",
    re.IGNORECASE,
)


def _refuses(content: str) -> bool:
    return _REFUSAL.search(" ".join(content.split())) is not None


async def _lock_request_id(session: AsyncSession, client_request_id: UUID) -> None:
    # The same key can be stored on a Study or a lesson receipt; lock before checking either table.
    key = int.from_bytes(client_request_id.bytes[:8], "big", signed=True)
    await session.execute(select(func.pg_advisory_xact_lock(key)))


@dataclass(frozen=True)
class StoredPlanDraft:
    plan_id: UUID
    version: int
    snapshot: PlanSnapshot
    changes: tuple[PlanBlockChange, ...]
    event_seq: int


@dataclass(frozen=True)
class PlanCanvasReference:
    plan_id: UUID
    canvas_block_id: UUID
    latest_version: int


@dataclass(frozen=True)
class CoverageService:
    session_factory: async_sessionmaker[AsyncSession]
    wake_channel: StudyWakeChannel

    async def mark_coverage(
        self,
        *,
        study_id: UUID,
        user_id: UUID,
        run_id: UUID,
        plan_item_id: UUID,
        state: CoverageState,
        evidence: str,
    ) -> CoverageReceipt:
        async with self.session_factory() as session, session.begin():
            study = await lock_owned_study(session, user_id=user_id, study_id=study_id)
            if study.plan_item_id != plan_item_id:
                raise ConflictError(
                    "coverage may only update this Study's assigned plan item",
                    detail={"plan_item_id": str(plan_item_id)},
                )
            item = await session.get(PlanItem, plan_item_id, with_for_update=True)
            if item is None:
                raise NotFoundError("Plan item", str(plan_item_id))
            coverage = await session.get(PlanItemCoverage, plan_item_id, with_for_update=True)
            evidence_summary = evidence if state == "covered" else None
            evidence_study_id = study.id if state == "covered" else None
            if coverage is None:
                coverage = PlanItemCoverage(
                    plan_item_id=plan_item_id,
                    state=state,
                    evidence_summary=evidence_summary,
                    evidence_study_id=evidence_study_id,
                )
                session.add(coverage)
            else:
                coverage.state = state
                coverage.evidence_summary = evidence_summary
                coverage.evidence_study_id = evidence_study_id
            event_seq = await next_event_seq(session, study.id)
            session.add(
                RunEvent(
                    study_id=study.id,
                    event_seq=event_seq,
                    run_id=run_id,
                    kind="coverage.updated",
                    payload={
                        "plan_item_id": str(plan_item_id),
                        "state": state,
                        "evidence_summary": evidence_summary,
                        "evidence_study_id": str(evidence_study_id)
                        if evidence_study_id is not None
                        else None,
                    },
                )
            )
            receipt = CoverageReceipt(
                plan_item_id=plan_item_id,
                state=state,
                evidence_summary=evidence_summary,
                evidence_study_id=evidence_study_id,
                event_seq=event_seq,
            )
        await self.wake_channel.poke(study_id)
        return receipt


class PlanService:
    def __init__(
        self,
        *,
        session_factory: async_sessionmaker[AsyncSession],
        wake_channel: StudyWakeChannel,
    ) -> None:
        self._session_factory = session_factory
        self._wake_channel = wake_channel

    async def create_draft(self, *, study_id: UUID, user_id: UUID) -> UUID:
        async with self._session_factory() as session, session.begin():
            study = await lock_owned_study(session, user_id=user_id, study_id=study_id)
            plan = Plan(origin_study_id=study.id, status="draft", latest_version=0)
            session.add(plan)
            await session.flush()
            return plan.id

    async def attach_canvas_block(
        self,
        *,
        study_id: UUID,
        user_id: UUID,
        plan_id: UUID,
        canvas_block_id: UUID,
    ) -> None:
        async with self._session_factory() as session, session.begin():
            await lock_owned_study(session, user_id=user_id, study_id=study_id)
            plan = await self._owned_plan(session, plan_id=plan_id, study_id=study_id, lock=True)
            plan.canvas_block_id = canvas_block_id

    async def store_draft(
        self,
        *,
        study_id: UUID,
        user_id: UUID,
        plan_id: UUID,
        expected_version: int,
        goal: str,
        draft: PlanDraft,
        source_ids: tuple[UUID, ...],
        constraints: tuple[str, ...] = (),
    ) -> StoredPlanDraft:
        async with self._session_factory() as session, session.begin():
            study = await lock_owned_study(session, user_id=user_id, study_id=study_id)
            plan = await self._owned_plan(session, plan_id=plan_id, study_id=study_id, lock=True)
            if plan.latest_version != expected_version:
                raise ConflictError(
                    "expected_version is stale",
                    detail={"expected": expected_version, "actual": plan.latest_version},
                )
            await self._validate_draft_source_ranges(
                session,
                study=study,
                draft=draft,
                source_ids=source_ids,
            )
            previous = (
                await self._snapshot(session, plan.id, plan.latest_version)
                if plan.latest_version > 0
                else None
            )
            existing_items = {
                item.item_key: item
                for item in (
                    await session.scalars(
                        select(PlanItem).where(PlanItem.plan_id == plan.id).with_for_update()
                    )
                ).all()
            }
            item_keys = {item.item_key for item in draft.items}
            now = datetime.now(UTC)
            for item_key, item in existing_items.items():
                if item_key not in item_keys:
                    item.retired_at = now
            identities: dict[str, PlanItem] = {}
            for item in draft.items:
                identity = existing_items.get(item.item_key)
                if identity is None:
                    identity = PlanItem(plan_id=plan.id, item_key=item.item_key)
                    session.add(identity)
                else:
                    identity.retired_at = None
                identities[item.item_key] = identity
            await session.flush()
            snapshot = PlanSnapshot(
                title=draft.title,
                overview=draft.overview,
                goal=goal,
                source_ids=source_ids,
                constraints=constraints,
                items=tuple(
                    PlanSnapshotItem(
                        plan_item_id=identities[item.item_key].id,
                        item_key=item.item_key,
                        title=item.title,
                        objective=item.objective,
                        prerequisites=item.prerequisites,
                        page_ranges=item.page_ranges,
                    )
                    for item in draft.items
                ),
            )
            changes = _plan_changes(previous, draft)
            version = plan.latest_version + 1
            session.add(
                PlanVersion(
                    plan_id=plan.id,
                    version=version,
                    snapshot=snapshot.model_dump(mode="json"),
                    # Stamped from the application clock, like StudyMessage, because
                    # missing_acceptance orders the two against each other. Left to the column's
                    # server_default they come from different clocks, and a database whose clock
                    # leads the application's by more than the gap between a proposal and the reply
                    # to it reads an accepted plan as never seen.
                    created_at=datetime.now(UTC),
                )
            )
            plan.latest_version = version
            event_seq = await next_event_seq(session, study.id)
            session.add(
                RunEvent(
                    study_id=study.id,
                    event_seq=event_seq,
                    run_id=None,
                    kind="plan.updated",
                    payload={"plan_id": str(plan.id), "version": version, "status": plan.status},
                )
            )
        await self._wake_channel.poke(study_id)
        return StoredPlanDraft(
            plan_id=plan_id,
            version=version,
            snapshot=snapshot,
            changes=changes,
            event_seq=event_seq,
        )

    async def latest_draft(
        self,
        *,
        study_id: UUID,
        user_id: UUID,
        plan_id: UUID,
    ) -> tuple[PlanCanvasReference, PlanSnapshot]:
        async with self._session_factory() as session:
            await lock_owned_study(session, user_id=user_id, study_id=study_id)
            plan = await self._owned_plan(session, plan_id=plan_id, study_id=study_id, lock=False)
            if plan.latest_version < 1 or plan.canvas_block_id is None:
                raise ConflictError("plan is not ready for revision")
            snapshot = await self._snapshot(session, plan.id, plan.latest_version)
            return (
                PlanCanvasReference(
                    plan_id=plan.id,
                    canvas_block_id=plan.canvas_block_id,
                    latest_version=plan.latest_version,
                ),
                snapshot,
            )

    async def plan_block(
        self,
        *,
        plan_id: UUID,
        version: int,
        snapshot: PlanSnapshot,
        drafting: bool = False,
        changes: tuple[PlanBlockChange, ...] = (),
    ) -> PlanBlock:
        coverage: dict[UUID, CoverageState] = {}
        async with self._session_factory() as session:
            rows = (
                await session.execute(
                    select(PlanItemCoverage.plan_item_id, PlanItemCoverage.state).where(
                        PlanItemCoverage.plan_item_id.in_([item.plan_item_id for item in snapshot.items])
                    )
                )
            ).all()
            coverage = {item_id: state for item_id, state in rows}
        return PlanBlock(
            plan_id=plan_id,
            version=version if version > 0 else None,
            status="drafting" if drafting else "validated",
            title=snapshot.title,
            changes=changes,
            items=tuple(
                PlanBlockItem(
                    item_key=item.item_key,
                    title=item.title,
                    objective=item.objective,
                    status=coverage.get(item.plan_item_id, "not_started"),
                )
                for item in snapshot.items
            ),
        )

    async def create_topic(
        self,
        *,
        study_id: UUID,
        user_id: UUID,
        request: TopicCreateRequest,
    ) -> TopicReceipt:
        async with self._session_factory() as session, session.begin():
            study = await lock_owned_study(session, user_id=user_id, study_id=study_id)
            topic = Topic(user_id=user_id, name=request.name, goal=request.goal)
            session.add(topic)
            await session.flush()
            event_seq = await next_event_seq(session, study.id)
            session.add(
                RunEvent(
                    study_id=study.id,
                    event_seq=event_seq,
                    run_id=None,
                    kind="topic.updated",
                    payload={"topic_id": str(topic.id), "action": "created"},
                )
            )
            receipt = TopicReceipt(
                topic_id=topic.id,
                name=topic.name,
                goal=topic.goal,
                event_seq=event_seq,
            )
        await self._wake_channel.poke(study_id)
        return receipt

    async def adopt(
        self,
        *,
        study_id: UUID,
        user_id: UUID,
        plan_id: UUID,
        version: int,
        topic_id: UUID | None,
        new_topic: TopicCreateRequest | None,
        plan_item_id: UUID | None,
    ) -> AdoptionReceipt:
        async with self._session_factory() as session, session.begin():
            study = await lock_owned_study(session, user_id=user_id, study_id=study_id)
            plan = await self._owned_plan(session, plan_id=plan_id, study_id=study_id, lock=True)
            if plan.status == "accepted":
                if plan.accepted_version != version:
                    raise ConflictError(
                        "accepted plan version differs from the requested version",
                        detail={"accepted_version": plan.accepted_version},
                    )
                if plan.topic_id is None:
                    raise RuntimeError("accepted plans require a topic")
                plan_event_seq = await self._adoption_event_seq(
                    session,
                    study_id=study.id,
                    plan_id=plan.id,
                    version=version,
                )
                return AdoptionReceipt(
                    plan_id=plan.id,
                    version=version,
                    topic_id=plan.topic_id,
                    study_id=study.id,
                    plan_item_id=study.plan_item_id,
                    event_seq=plan_event_seq + (2 if study.plan_item_id is not None else 1),
                )
            if plan.latest_version != version:
                raise ConflictError(
                    "requested plan version is not the latest proposal",
                    detail={"requested": version, "latest": plan.latest_version},
                )
            snapshot = await self._snapshot(session, plan.id, version)
            topic = await self._adoption_topic(
                session,
                user_id=user_id,
                topic_id=topic_id,
                new_topic=new_topic,
                snapshot=snapshot,
            )
            accepted = await session.scalar(
                select(Plan.id)
                .where(Plan.topic_id == topic.id, Plan.status == "accepted", Plan.id != plan.id)
                .with_for_update()
            )
            if accepted is not None:
                raise ConflictError("topic already has an accepted plan")
            mapped_item: PlanItem | None = None
            if plan_item_id is not None:
                mapped_item = await session.scalar(
                    select(PlanItem)
                    .where(PlanItem.id == plan_item_id, PlanItem.plan_id == plan.id)
                    .with_for_update()
                )
                if mapped_item is None:
                    raise NotFoundError("Plan item", str(plan_item_id))
            plan.status = "accepted"
            plan.topic_id = topic.id
            plan.accepted_version = version
            study.topic_id = topic.id
            study.plan_item_id = mapped_item.id if mapped_item is not None else None
            await session.flush()
            if mapped_item is not None:
                coverage = await session.get(PlanItemCoverage, mapped_item.id, with_for_update=True)
                if coverage is None:
                    session.add(PlanItemCoverage(plan_item_id=mapped_item.id, state="in_progress"))
                else:
                    coverage.state = "in_progress"
                    coverage.evidence_summary = None
                    coverage.evidence_study_id = None
            sources = (
                await session.scalars(
                    select(Source)
                    .where(Source.study_id == study.id, Source.deleted_at.is_(None))
                    .order_by(Source.created_at, Source.id)
                    .with_for_update()
                )
            ).all()
            for source in sources:
                source.study_id = None
                source.topic_id = topic.id
            event_seq = await next_event_seq(session, study.id)
            events = [
                RunEvent(
                    study_id=study.id,
                    event_seq=event_seq,
                    run_id=None,
                    kind="plan.updated",
                    payload={"plan_id": str(plan.id), "version": version, "status": "accepted"},
                ),
                RunEvent(
                    study_id=study.id,
                    event_seq=event_seq + 1,
                    run_id=None,
                    kind="topic.updated",
                    payload={"topic_id": str(topic.id), "action": "adopted"},
                ),
            ]
            if mapped_item is not None:
                events.append(
                    RunEvent(
                        study_id=study.id,
                        event_seq=event_seq + 2,
                        run_id=None,
                        kind="coverage.updated",
                        payload={
                            "plan_item_id": str(mapped_item.id),
                            "state": "in_progress",
                            "evidence_summary": None,
                            "evidence_study_id": None,
                        },
                    )
                )
            session.add_all(events)
            receipt = AdoptionReceipt(
                plan_id=plan.id,
                version=version,
                topic_id=topic.id,
                study_id=study.id,
                plan_item_id=mapped_item.id if mapped_item is not None else None,
                event_seq=event_seq + len(events) - 1,
            )
        await self._wake_channel.poke(study_id)
        return receipt

    async def create_topic_study(
        self,
        *,
        user_id: UUID,
        topic_id: UUID,
        client_request_id: UUID,
    ) -> TopicStudyReceipt:
        async with self._session_factory() as session, session.begin():
            await _lock_request_id(session, client_request_id)
            topic = await self._owned_topic(session, user_id=user_id, topic_id=topic_id, lock=True)
            if await session.get(LessonLaunchReceipt, client_request_id) is not None:
                raise ConflictError("client_request_id is already used by a lesson launch")
            existing = await session.scalar(
                select(Study).where(Study.client_request_id == client_request_id).with_for_update()
            )
            if existing is not None:
                if existing.user_id != user_id or existing.topic_id != topic.id:
                    raise ConflictError("client_request_id is already used by another study")
                return TopicStudyReceipt(
                    topic_id=topic.id,
                    study_id=existing.id,
                    route=f"/studies/{existing.id}",
                )
            study = Study(
                user_id=user_id,
                topic_id=topic.id,
                client_request_id=client_request_id,
                title=UNTITLED_STUDY_TITLE,
                language=UNDETERMINED_LANGUAGE,
                canvas_version=0,
                last_activity_at=datetime.now(UTC),
            )
            session.add(study)
            await session.flush()
            return TopicStudyReceipt(topic_id=topic.id, study_id=study.id, route=f"/studies/{study.id}")

    async def start_lesson(
        self,
        *,
        user_id: UUID,
        topic_id: UUID,
        plan_item_id: UUID | None,
        client_request_id: UUID,
        study_id: UUID | None = None,
    ) -> LessonLaunch:
        wake_ids: list[UUID] = []
        async with self._session_factory() as session, session.begin():
            await _lock_request_id(session, client_request_id)
            topic = await self._owned_topic(session, user_id=user_id, topic_id=topic_id, lock=True)
            stored = await session.get(LessonLaunchReceipt, client_request_id)
            if stored is not None:
                launched_study = await session.get(Study, stored.study_id)
                receipt = LessonLaunch.model_validate(stored.receipt)
                if (
                    launched_study is None
                    or launched_study.user_id != user_id
                    or receipt.topic_id != topic.id
                ):
                    raise ConflictError("client_request_id is already used by another study")
                return receipt
            existing = await session.scalar(
                select(Study).where(Study.client_request_id == client_request_id).with_for_update()
            )
            if existing is not None:
                if existing.user_id != user_id or existing.topic_id != topic.id:
                    raise ConflictError("client_request_id is already used by another study")
                run = await session.scalar(
                    select(Run)
                    .where(Run.study_id == existing.id, Run.trigger == "lesson_start")
                    .order_by(Run.run_seq)
                    .limit(1)
                )
                if run is None:
                    raise RuntimeError("a lesson-created study requires its initial run")
                return LessonLaunch(
                    topic_id=topic.id,
                    study_id=existing.id,
                    plan_item_id=existing.plan_item_id,
                    run_id=run.id,
                    route=f"/studies/{existing.id}",
                )
            plan = await session.scalar(
                select(Plan).where(Plan.topic_id == topic.id, Plan.status == "accepted").with_for_update()
            )
            if plan is None or plan.accepted_version is None:
                raise ConflictError("topic has no accepted plan")
            snapshot = await self._snapshot(session, plan.id, plan.accepted_version)
            item = await self._lesson_item(
                session,
                plan_id=plan.id,
                snapshot=snapshot,
                requested_id=plan_item_id,
            )
            already = await self._launch_if_already_this_study(
                session,
                user_id=user_id,
                topic_id=topic.id,
                study_id=study_id,
                item_id=item.id,
            )
            if already is not None:
                session.add(
                    LessonLaunchReceipt(
                        client_request_id=client_request_id,
                        study_id=already.study_id,
                        receipt=already.model_dump(mode="json"),
                    )
                )
                return already
            # The learner already saw this title on the Topic. item_key is an identity slug;
            # title-casing it minted names like "Levels" that chrome never replaced.
            lesson_title = next(
                (
                    snapshot_item.title
                    for snapshot_item in snapshot.items
                    if snapshot_item.plan_item_id == item.id
                ),
                item.item_key.replace("_", " ").title(),
            )
            reused = await self._launch_into_empty_assigned(
                session, topic_id=topic.id, item_id=item.id, title=lesson_title
            )
            if reused is not None:
                launch = reused
                wake_ids.append(launch.study_id)
            else:
                now = datetime.now(UTC)
                study = Study(
                    user_id=user_id,
                    topic_id=topic.id,
                    plan_item_id=item.id,
                    client_request_id=client_request_id,
                    title=lesson_title,
                    language=UNDETERMINED_LANGUAGE,
                    canvas_version=0,
                    last_activity_at=now,
                )
                session.add(study)
                await session.flush()
                run = Run(
                    study_id=study.id,
                    run_seq=1,
                    trigger="lesson_start",
                    status="running",
                    model_messages=[],
                    schema_version=1,
                    started_at=now,
                )
                session.add(run)
                await session.flush()
                coverage = await session.get(PlanItemCoverage, item.id, with_for_update=True)
                if coverage is None:
                    session.add(PlanItemCoverage(plan_item_id=item.id, state="in_progress"))
                else:
                    coverage.state = "in_progress"
                    coverage.evidence_summary = None
                    coverage.evidence_study_id = None
                coverage_payload = {
                    "plan_item_id": str(item.id),
                    "state": "in_progress",
                    "evidence_summary": None,
                    "evidence_study_id": None,
                }
                events = [
                    RunEvent(
                        study_id=study.id,
                        event_seq=1,
                        run_id=run.id,
                        kind="run.started",
                        payload=run_started_payload(run),
                    ),
                    RunEvent(
                        study_id=study.id,
                        event_seq=2,
                        run_id=run.id,
                        kind="coverage.updated",
                        payload=coverage_payload,
                    ),
                ]
                # Origin chips are restore-derived; this is the notification that puts a door on that rail.
                if plan.origin_study_id is not None and plan.origin_study_id != study.id:
                    origin = await session.scalar(
                        select(Study)
                        .where(Study.id == plan.origin_study_id, Study.deleted_at.is_(None))
                        .with_for_update()
                    )
                    if origin is not None:
                        events.append(
                            RunEvent(
                                study_id=origin.id,
                                event_seq=await next_event_seq(session, origin.id),
                                run_id=None,
                                kind="coverage.updated",
                                payload=coverage_payload,
                            )
                        )
                        wake_ids.append(origin.id)
                session.add_all(events)
                launch = LessonLaunch(
                    topic_id=topic.id,
                    study_id=study.id,
                    plan_item_id=item.id,
                    run_id=run.id,
                    route=f"/studies/{study.id}",
                )
                wake_ids.append(study.id)
            session.add(
                LessonLaunchReceipt(
                    client_request_id=client_request_id,
                    study_id=launch.study_id,
                    receipt=launch.model_dump(mode="json"),
                )
            )
        for wake_id in wake_ids:
            await self._wake_channel.poke(wake_id)
        return launch

    # Same Study, same item: empty-assigned reuse still queues a follow-up compose. Return this route.
    async def _launch_if_already_this_study(
        self,
        session: AsyncSession,
        *,
        user_id: UUID,
        topic_id: UUID,
        study_id: UUID | None,
        item_id: UUID,
    ) -> LessonLaunch | None:
        if study_id is None:
            return None
        current = await session.scalar(
            select(Study)
            .where(
                Study.id == study_id,
                Study.user_id == user_id,
                Study.topic_id == topic_id,
                Study.plan_item_id == item_id,
                Study.deleted_at.is_(None),
            )
            .with_for_update()
        )
        if current is None:
            return None
        run = await session.scalar(
            select(Run).where(Run.study_id == current.id).order_by(Run.run_seq.desc()).limit(1)
        )
        if run is None:
            raise RuntimeError("an assigned lesson study requires a run")
        return LessonLaunch(
            topic_id=topic_id,
            study_id=current.id,
            plan_item_id=item_id,
            run_id=run.id,
            route=f"/studies/{current.id}",
        )

    async def _launch_into_empty_assigned(
        self,
        session: AsyncSession,
        *,
        topic_id: UUID,
        item_id: UUID,
        title: str,
    ) -> LessonLaunch | None:
        assigned = await session.scalar(
            select(Study)
            .where(
                Study.topic_id == topic_id,
                Study.plan_item_id == item_id,
                Study.deleted_at.is_(None),
                Study.canvas_version == 0,
            )
            .order_by(Study.last_activity_at.desc(), Study.id)
            .limit(1)
            .with_for_update()
        )
        if assigned is None:
            return None
        now = datetime.now(UTC)
        live = await session.scalar(
            select(Run)
            .where(
                Run.study_id == assigned.id,
                Run.status.in_(("running", "queued", "cancel_requested")),
            )
            .order_by(Run.run_seq)
            .limit(1)
        )
        if live is None:
            live = Run(
                study_id=assigned.id,
                run_seq=await next_run_seq(session, assigned.id),
                trigger="lesson_start",
                status="running",
                model_messages=[],
                schema_version=1,
                started_at=now,
            )
            session.add(live)
            await session.flush()
            session.add(
                RunEvent(
                    study_id=assigned.id,
                    event_seq=await next_event_seq(session, assigned.id),
                    run_id=live.id,
                    kind="run.started",
                    payload=run_started_payload(live),
                )
            )
        assigned.title = title
        assigned.last_activity_at = now
        return LessonLaunch(
            topic_id=topic_id,
            study_id=assigned.id,
            plan_item_id=item_id,
            run_id=live.id,
            route=f"/studies/{assigned.id}",
        )

    async def accept_plan(
        self,
        *,
        user_id: UUID,
        plan_id: UUID,
        version: int,
    ) -> AdoptionReceipt:
        async with self._session_factory() as session:
            origin_study_id = await session.scalar(
                select(Plan.origin_study_id)
                .join(Study, Study.id == Plan.origin_study_id)
                .where(Plan.id == plan_id, Study.user_id == user_id, Study.deleted_at.is_(None))
            )
        if origin_study_id is None:
            raise NotFoundError("Plan", str(plan_id))
        return await self.adopt(
            study_id=origin_study_id,
            user_id=user_id,
            plan_id=plan_id,
            version=version,
            topic_id=None,
            new_topic=None,
            plan_item_id=None,
        )

    async def missing_acceptance(
        self,
        *,
        study_id: UUID,
        run_id: UUID,
        plan_id: UUID,
        version: int,
    ) -> MissingConsent | None:
        """Report why this turn is not the learner accepting that plan version, or None when it is."""
        async with self._session_factory() as session:
            spoken = await self._learner_message(session, study_id=study_id, run_id=run_id)
            if spoken is None:
                return "no_learner_message"
            content, spoken_at = spoken
            proposed_at = await session.scalar(
                select(PlanVersion.created_at).where(
                    PlanVersion.plan_id == plan_id, PlanVersion.version == version
                )
            )
        # Acceptance must answer a proposal the learner had already read, not one authored this turn.
        # The ordering spans a model turn and human reply, so timestamp resolution is sufficient.
        if proposed_at is None or proposed_at >= spoken_at:
            return "unseen_proposal"
        return "refused" if _refuses(content) else None

    async def missing_topic_intent(
        self,
        *,
        study_id: UUID,
        run_id: UUID,
    ) -> MissingConsent | None:
        """Report why this turn cannot be the learner asking for a Topic, or None when it may be."""
        async with self._session_factory() as session:
            spoken = await self._learner_message(session, study_id=study_id, run_id=run_id)
        if spoken is None:
            return "no_learner_message"
        return "refused" if _refuses(spoken[0]) else None

    async def _learner_message(
        self,
        session: AsyncSession,
        *,
        study_id: UUID,
        run_id: UUID,
    ) -> tuple[str, datetime] | None:
        row = (
            await session.execute(
                select(StudyMessage.content, StudyMessage.created_at).where(
                    StudyMessage.study_id == study_id,
                    StudyMessage.run_id == run_id,
                    StudyMessage.role == "user",
                )
            )
        ).first()
        if row is None:
            return None
        content, created_at = row
        return content, created_at

    async def _owned_plan(
        self,
        session: AsyncSession,
        *,
        plan_id: UUID,
        study_id: UUID,
        lock: bool,
    ) -> Plan:
        statement = select(Plan).where(Plan.id == plan_id, Plan.origin_study_id == study_id)
        if lock:
            statement = statement.with_for_update()
        plan = await session.scalar(statement)
        if plan is None:
            raise NotFoundError("Plan", str(plan_id))
        return plan

    async def _owned_topic(
        self,
        session: AsyncSession,
        *,
        user_id: UUID,
        topic_id: UUID,
        lock: bool,
    ) -> Topic:
        statement = select(Topic).where(
            Topic.id == topic_id,
            Topic.user_id == user_id,
            Topic.deleted_at.is_(None),
        )
        if lock:
            statement = statement.with_for_update()
        topic = await session.scalar(statement)
        if topic is None:
            raise NotFoundError("Topic", str(topic_id))
        return topic

    async def _adoption_topic(
        self,
        session: AsyncSession,
        *,
        user_id: UUID,
        topic_id: UUID | None,
        new_topic: TopicCreateRequest | None,
        snapshot: PlanSnapshot,
    ) -> Topic:
        if topic_id is not None:
            if new_topic is not None:
                raise ConflictError("adoption must create or select one topic")
            return await self._owned_topic(session, user_id=user_id, topic_id=topic_id, lock=True)
        if new_topic is None:
            new_topic = TopicCreateRequest(name=snapshot.title, goal=snapshot.goal)
        topic = Topic(user_id=user_id, name=new_topic.name, goal=new_topic.goal)
        session.add(topic)
        await session.flush()
        return topic

    async def _snapshot(self, session: AsyncSession, plan_id: UUID, version: int) -> PlanSnapshot:
        snapshot = await session.scalar(
            select(PlanVersion.snapshot).where(PlanVersion.plan_id == plan_id, PlanVersion.version == version)
        )
        if snapshot is None:
            raise NotFoundError("Plan version", f"{plan_id}:{version}")
        return PlanSnapshot.model_validate(snapshot)

    async def _adoption_event_seq(
        self,
        session: AsyncSession,
        *,
        study_id: UUID,
        plan_id: UUID,
        version: int,
    ) -> int:
        event_seq = await session.scalar(
            select(RunEvent.event_seq)
            .where(
                RunEvent.study_id == study_id,
                RunEvent.kind == "plan.updated",
                RunEvent.payload["plan_id"].astext == str(plan_id),
                RunEvent.payload["version"].as_integer() == version,
                RunEvent.payload["status"].astext == "accepted",
            )
            .order_by(RunEvent.event_seq.desc())
            .limit(1)
        )
        if event_seq is None:
            raise RuntimeError("accepted plans require an adoption event")
        return event_seq

    async def _lesson_item(
        self,
        session: AsyncSession,
        *,
        plan_id: UUID,
        snapshot: PlanSnapshot,
        requested_id: UUID | None,
    ) -> PlanItem:
        item_rows = {
            item.id: item
            for item in (
                await session.scalars(select(PlanItem).where(PlanItem.plan_id == plan_id).with_for_update())
            ).all()
        }
        if requested_id is not None:
            item = item_rows.get(requested_id)
            if item is None:
                raise NotFoundError("Plan item", str(requested_id))
            return item
        coverage_rows = {
            item_id: state
            for item_id, state in (
                await session.execute(
                    select(PlanItemCoverage.plan_item_id, PlanItemCoverage.state).where(
                        PlanItemCoverage.plan_item_id.in_(item_rows)
                    )
                )
            ).all()
        }
        for snapshot_item in snapshot.items:
            if coverage_rows.get(snapshot_item.plan_item_id, "not_started") != "covered":
                item = item_rows.get(snapshot_item.plan_item_id)
                if item is not None:
                    return item
        raise ConflictError("all plan items are already covered")

    async def _validate_draft_source_ranges(
        self,
        session: AsyncSession,
        *,
        study: Study,
        draft: PlanDraft,
        source_ids: tuple[UUID, ...],
    ) -> None:
        ranges = tuple(page_range for item in draft.items for page_range in item.page_ranges)
        if not ranges:
            return
        if not source_ids:
            raise ConflictError("plan draft references a source that was not selected")
        ownership = Source.study_id == study.id
        if study.topic_id is not None:
            ownership = or_(ownership, Source.topic_id == study.topic_id)
        rows = (
            await session.execute(
                select(Source.id, Source.page_count).where(
                    Source.id.in_(source_ids),
                    Source.user_id == study.user_id,
                    Source.status == "ready",
                    Source.deleted_at.is_(None),
                    ownership,
                )
            )
        ).all()
        page_counts = {source_id: page_count for source_id, page_count in rows}
        invalid = tuple(
            page_range
            for page_range in ranges
            if (
                (page_count := page_counts.get(page_range.source_id)) is None
                or page_range.end_page > page_count
            )
        )
        if invalid:
            raise ConflictError(
                "plan draft contains unavailable source pages",
                detail={
                    "page_ranges": [
                        {
                            "source_id": str(page_range.source_id),
                            "start_page": page_range.start_page,
                            "end_page": page_range.end_page,
                        }
                        for page_range in invalid
                    ]
                },
            )


def _plan_changes(
    previous: PlanSnapshot | None,
    draft: PlanDraft,
) -> tuple[PlanBlockChange, ...]:
    if previous is None:
        return ()
    previous_by_key = {item.item_key: item for item in previous.items}
    draft_by_key = {item.item_key: item for item in draft.items}
    changes = [
        PlanBlockChange(
            kind="added" if previous_item is None else "updated",
            title=item.title,
        )
        for item in draft.items
        if (previous_item := previous_by_key.get(item.item_key)) is None
        or previous_item.as_draft_item() != item
    ]
    changes.extend(
        PlanBlockChange(kind="removed", title=item.title)
        for item in previous.items
        if item.item_key not in draft_by_key
    )
    return tuple(changes)
