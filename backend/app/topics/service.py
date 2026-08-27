from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import NotFoundError
from app.plans.models import Plan, PlanItemCoverage, PlanVersion
from app.plans.schemas import (
    PlanItemView,
    PlanSnapshot,
    TopicDashboard,
    TopicPlanView,
    TopicStudyView,
)
from app.studies.models import Study
from app.topics.models import Topic


async def set_topic_deleted(
    *,
    session: AsyncSession,
    user_id: UUID,
    topic_id: UUID,
    deleted: bool,
) -> None:
    # §4.6 soft delete is shallow: studies in the topic keep their own deleted_at (children survive).
    topic = await session.scalar(
        select(Topic).where(Topic.id == topic_id, Topic.user_id == user_id).with_for_update()
    )
    if topic is None:
        raise NotFoundError("Topic", str(topic_id))
    topic.deleted_at = datetime.now(UTC) if deleted else None


async def get_topic_dashboard(
    *,
    session: AsyncSession,
    user_id: UUID,
    topic_id: UUID,
) -> TopicDashboard:
    topic = await session.scalar(
        select(Topic).where(
            Topic.id == topic_id,
            Topic.user_id == user_id,
            Topic.deleted_at.is_(None),
        )
    )
    if topic is None:
        raise NotFoundError("Topic", str(topic_id))
    plan = await session.scalar(select(Plan).where(Plan.topic_id == topic.id, Plan.status == "accepted"))
    studies = tuple(
        (
            await session.scalars(
                select(Study)
                .where(Study.topic_id == topic.id, Study.deleted_at.is_(None))
                .order_by(Study.last_activity_at.desc(), Study.id)
            )
        ).all()
    )
    study_views = tuple(
        TopicStudyView(
            id=study.id,
            title=study.title,
            language=study.language,
            plan_item_id=study.plan_item_id,
            last_activity_at=study.last_activity_at,
        )
        for study in studies
    )
    if plan is None or plan.accepted_version is None:
        return TopicDashboard(
            id=topic.id,
            name=topic.name,
            goal=topic.goal,
            accepted_plan=None,
            next_plan_item_id=None,
            studies=study_views,
        )
    snapshot_payload = await session.scalar(
        select(PlanVersion.snapshot).where(
            PlanVersion.plan_id == plan.id,
            PlanVersion.version == plan.accepted_version,
        )
    )
    if snapshot_payload is None:
        raise RuntimeError("accepted plan is missing its snapshot")
    snapshot = PlanSnapshot.model_validate(snapshot_payload)
    item_ids = tuple(item.plan_item_id for item in snapshot.items)
    coverage = {
        item_id: state
        for item_id, state in (
            await session.execute(
                select(PlanItemCoverage.plan_item_id, PlanItemCoverage.state).where(
                    PlanItemCoverage.plan_item_id.in_(item_ids)
                )
            )
        ).all()
    }
    studies_by_item: dict[UUID, Study] = {}
    for study in studies:
        if study.plan_item_id is None:
            continue
        assigned = studies_by_item.get(study.plan_item_id)
        # Most-recent first. A Covered row must open the study that taught the item, not a
        # newer empty twin start_lesson minted after the canvas already existed.
        if assigned is None or (assigned.canvas_version == 0 and study.canvas_version > 0):
            studies_by_item[study.plan_item_id] = study
    item_views: list[PlanItemView] = []
    for item in snapshot.items:
        assigned = studies_by_item.get(item.plan_item_id)
        item_views.append(
            PlanItemView(
                id=item.plan_item_id,
                item_key=item.item_key,
                title=item.title,
                objective=item.objective,
                prerequisites=item.prerequisites,
                page_ranges=item.page_ranges,
                state=coverage.get(item.plan_item_id, "not_started"),
                study_id=None if assigned is None else assigned.id,
                has_canvas=assigned is not None and assigned.canvas_version > 0,
            )
        )
    items = tuple(item_views)
    next_item = next((item.id for item in items if item.state != "covered"), None)
    return TopicDashboard(
        id=topic.id,
        name=topic.name,
        goal=topic.goal,
        accepted_plan=TopicPlanView(
            id=plan.id,
            version=plan.accepted_version,
            title=snapshot.title,
            overview=snapshot.overview,
            items=items,
        ),
        next_plan_item_id=next_item,
        studies=study_views,
    )
