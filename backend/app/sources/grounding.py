from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.sources.models import Source, SourcePage
from app.studies.models import Study


@dataclass(frozen=True)
class GroundingSlice:
    source_id: UUID
    page_number: int
    title: str | None
    content: str


async def build_grounding_pack(
    session: AsyncSession,
    study: Study,
    *,
    token_budget: int,
    source_ids: tuple[UUID, ...] | None = None,
) -> tuple[GroundingSlice, ...]:
    """Whole-deck pack of ready-source pages, capped at the grounding token budget (§4.7)."""
    ownership = [Source.study_id == study.id]
    if study.topic_id is not None:
        ownership.append(Source.topic_id == study.topic_id)
    statement = (
        select(
            SourcePage.source_id, SourcePage.number, SourcePage.title, SourcePage.text, SourcePage.token_count
        )
        .join(Source, Source.id == SourcePage.source_id)
        .where(
            Source.user_id == study.user_id,
            Source.status == "ready",
            Source.deleted_at.is_(None),
            or_(*ownership),
        )
        .order_by(SourcePage.source_id, SourcePage.number)
    )
    if source_ids is not None:
        statement = statement.where(SourcePage.source_id.in_(source_ids))
    rows = (await session.execute(statement)).all()

    slices: list[GroundingSlice] = []
    spent = 0
    for source_id, number, title, text, token_count in rows:
        content = text.strip()
        if not content:
            continue
        if slices and spent + token_count > token_budget:
            break
        slices.append(GroundingSlice(source_id=source_id, page_number=number, title=title, content=content))
        spent += token_count
    return tuple(slices)
