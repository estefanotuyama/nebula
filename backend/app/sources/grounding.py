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


@dataclass(frozen=True)
class GroundingPack:
    pages: tuple[GroundingSlice, ...]
    omitted_pages: int
    omitted: tuple[tuple[UUID, int], ...] = ()


async def build_grounding_pack(
    session: AsyncSession,
    study: Study,
    *,
    token_budget: int,
    source_ids: tuple[UUID, ...] | None = None,
    required_pages: frozenset[tuple[UUID, int]] = frozenset(),
    required_only: bool = False,
) -> GroundingPack:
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
        scope = {*source_ids, *(source_id for source_id, _ in required_pages)}
        statement = statement.where(SourcePage.source_id.in_(scope))
    rows = (await session.execute(statement)).all()
    if required_only:
        # The caller named the candidate set (plan-item page ranges). Leaving the rest of the deck
        # in would spend the budget on the truncated prefix the selector exists to replace.
        rows = [row for row in rows if (row.source_id, row.number) in required_pages]

    # Required pages lead so the budget spends itself on them first: pages arrive in (source, number)
    # order, so without this the tail of every deck is what silently disappears -- including the page
    # the Tutor read by hand precisely because the pack had omitted it.
    ordered = [
        *(row for row in rows if (row.source_id, row.number) in required_pages),
        *(row for row in rows if (row.source_id, row.number) not in required_pages),
    ]

    slices: list[GroundingSlice] = []
    omitted: list[tuple[UUID, int]] = []
    spent = 0
    for source_id, number, title, text, token_count in ordered:
        content = text.strip()
        if not content:
            # Counting a skipped blank as omitted is what stops a ready deck of empty slides from
            # reading as page_count=N, omitted_pages=0.
            omitted.append((source_id, number))
            continue
        if slices and spent + token_count > token_budget:
            omitted.append((source_id, number))
            continue
        slices.append(GroundingSlice(source_id=source_id, page_number=number, title=title, content=content))
        spent += token_count
    return GroundingPack(pages=tuple(slices), omitted_pages=len(omitted), omitted=tuple(omitted))
