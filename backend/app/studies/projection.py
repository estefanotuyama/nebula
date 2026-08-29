import json
from dataclasses import dataclass, replace
from datetime import date
from typing import Literal, cast
from uuid import UUID

from pydantic_ai import ModelMessage, ModelRequest, ModelResponse, SystemPromptPart
from pydantic_ai.messages import ModelMessagesTypeAdapter, ToolCallPart, ToolReturnPart, UserPromptPart
from sqlalchemy import and_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.deps import (
    CanvasDigestEntry,
    CanvasDigestItem,
    CanvasSectionDigest,
    GroundingOmittedPage,
    InteractionSignal,
    MemoryProjection,
    PinnedBlockPayload,
    SourceManifestItem,
    StudySnapshot,
    TopicNeighborProjection,
    TopicPlanItemProjection,
    TopicPlanProjection,
    TopicProjection,
)
from app.canvas.models import CanvasBlock
from app.core.config import settings
from app.memory.models import LearnerNote
from app.memory.prompt import render_tutor_learner_memory, tutor_memory_references
from app.memory.service import (
    TOPIC_MEMORY_INJECTION_CAP,
    USER_MEMORY_INJECTION_CAP,
    audience_language,
    learner_note_view,
    rank_notes,
    select_active_notes,
)
from app.plans.models import Plan, PlanItem, PlanItemCoverage, PlanVersion
from app.plans.schemas import PlanSnapshot
from app.runs.interactions import tutor_interaction_state
from app.runs.models import InteractionEvent, Run
from app.sources.grounding import build_grounding_pack
from app.sources.models import Source
from app.studies.models import Study, StudyMessage
from app.topics.models import Topic

CANVAS_COLLAPSE_THRESHOLD = 60
LATEST_CANVAS_BLOCK_COUNT = 12
RECENT_RUN_LIMIT = 24
RECENT_TURN_TOKEN_BUDGET = 6_000
# inspect_canvas and read_source_pages are count-capped at the tool, not size-capped. A completed
# turn that splices them verbatim can exceed RECENT_TURN_TOKEN_BUDGET alone; the newest run is
# always kept, so that dump evicts every earlier learner turn. Spec §3: never stale raw tool
# results in the window. Spec §4.2: persisted tool results are size-bounded.
STALE_TOOL_RESULT_CHAR_LIMIT = 1_000
_STALE_TOOL_RETURN_NAMES = frozenset({"inspect_canvas", "read_source_pages"})
_TRUNCATED_STALE_TOOL_RESULT: dict[str, object] = {"truncated": True}
_MEMORY_TOOL_NAMES = frozenset({"remember_note", "resolve_note"})
_HISTORICAL_MEMORY_RESULT: dict[str, object] = {
    "kind": "memory_mutation_receipt",
    "historical": True,
}
# Measured against the real surface, not assumed: tests/test_agent_prompts.py probes tutor_agent with
# a FunctionModel and estimates every tool's name, description and schema. All fourteen come to ~5 273
# once revise_canvas carries source_policy, and the smallest reachable set -- no Topic, no Source --
# still sits well under this, so 5 200 would understate every projection by the field that lets a
# rewrite honor strict_sources.
ACTIVE_TOOL_SCHEMA_TOKEN_RESERVE = 5_400
PROJECTION_TOKEN_BUDGET = 20_000
_TERMINAL_RUN_STATUSES = ("completed", "cancelled", "failed")

CanvasDigestRow = tuple[UUID, int, str, int, str, str]


@dataclass(frozen=True)
class StudyProjection:
    snapshot: StudySnapshot
    message_history: tuple[ModelMessage, ...]
    user_prompt: str | None


async def build_study_projection(
    session: AsyncSession,
    *,
    run_id: UUID,
    system_prompt: str,
    grounding_token_budget: int | None = None,
) -> StudyProjection | None:
    row = (
        await session.execute(
            select(Run, Study, StudyMessage.content, StudyMessage.pinned_block_id)
            .join(Study, Study.id == Run.study_id)
            .outerjoin(
                StudyMessage,
                and_(StudyMessage.run_id == Run.id, StudyMessage.role == "user"),
            )
            .where(Run.id == run_id)
        )
    ).one_or_none()
    if row is None:
        return None
    run, study, user_prompt, pinned_block_id = row
    if run.status not in {"running", "cancel_requested"}:
        return None

    digest_rows = tuple(
        cast(CanvasDigestRow, digest_row)
        for digest_row in (await session.execute(canvas_digest_statement(study.id))).all()
    )
    interaction_signals = tuple(
        InteractionSignal(
            event_id=event.event_id,
            block_id=event.block_id,
            block_revision=event.block_revision,
            kind=cast(Literal["quiz_answer", "predict_reveal_flip"], event.kind),
            delivery=cast(Literal["queued", "immediate"], event.delivery),
            state=tutor_interaction_state(event, block),
        )
        for event, block in (
            await session.execute(
                select(InteractionEvent, CanvasBlock)
                .join(CanvasBlock, CanvasBlock.id == InteractionEvent.block_id)
                .where(InteractionEvent.claimed_by_run_id == run.id)
                .order_by(InteractionEvent.occurred_at, InteractionEvent.event_id)
            )
        ).all()
    )
    pinned_block = await _pinned_block(session, study_id=study.id, block_id=pinned_block_id)
    topic = await _topic_projection(session, study)
    current_concept_keys = await _current_concept_keys(session, study)
    # The language is resolved from every active user note, not from the ten that survive the
    # injection cap: a learner with a busy memory would otherwise lose the language their whole
    # lesson is written in to a ranking that has no reason to keep a preference note.
    active_user_notes = await select_active_notes(
        session,
        user_id=study.user_id,
        scope="user",
        topic_id=None,
    )
    user_memory = tuple(
        _memory_projection(note)
        for note in rank_notes(active_user_notes, current_concept_keys=current_concept_keys)[
            :USER_MEMORY_INJECTION_CAP
        ]
    )
    topic_memory = ()
    if study.topic_id is not None:
        topic_memory = tuple(
            _memory_projection(note)
            for note in rank_notes(
                await select_active_notes(
                    session,
                    user_id=study.user_id,
                    scope="topic",
                    topic_id=study.topic_id,
                ),
                current_concept_keys=current_concept_keys,
            )[:TOPIC_MEMORY_INJECTION_CAP]
        )
    source_manifest = await _source_manifest(session, study)
    omitted_pages, omitted = await _grounding_omission(
        session,
        study,
        source_manifest,
        token_budget=(
            settings.source_grounding_token_budget
            if grounding_token_budget is None
            else grounding_token_budget
        ),
    )
    snapshot = StudySnapshot(
        study_id=study.id,
        user_id=study.user_id,
        topic_id=study.topic_id,
        title=study.title,
        # Not studies.language: no write path ever sets it (§3 places language in user memory, and
        # only the Tutor sees enough of the conversation to record it there).
        language=audience_language(active_user_notes),
        canvas_version=study.canvas_version,
        current_date=date.today(),
        thread_summary=cast(dict[str, object] | None, study.thread_summary),
        source_manifest=source_manifest,
        grounding_omitted_pages=omitted_pages,
        grounding_omitted=omitted,
        user_memory=user_memory,
        topic_memory=topic_memory,
        memory_note_refs=tutor_memory_references(user_memory, topic_memory),
        topic=topic,
        canvas_digest=_canvas_digest(digest_rows),
        interaction_signals=interaction_signals,
        pinned_block=pinned_block,
    )
    selected_turns = await _recent_turns(
        session,
        study_id=study.id,
        run_seq=run.run_seq,
        summary_through_run_seq=study.summary_through_run_seq,
    )
    projection = _projection_from_parts(
        snapshot=snapshot,
        system_prompt=system_prompt,
        selected_turns=selected_turns,
        user_prompt=user_prompt,
    )
    while selected_turns and estimate_projection_tokens(projection) > PROJECTION_TOKEN_BUDGET:
        selected_turns.pop()
        projection = _projection_from_parts(
            snapshot=snapshot,
            system_prompt=system_prompt,
            selected_turns=selected_turns,
            user_prompt=user_prompt,
        )
    if estimate_projection_tokens(projection) > PROJECTION_TOKEN_BUDGET:
        raise RuntimeError("study projection exceeds the token budget without recent turns")
    return projection


def estimate_projection_tokens(projection: StudyProjection) -> int:
    serialized_history = ModelMessagesTypeAdapter.dump_json(list(projection.message_history))
    user_prompt = projection.user_prompt or ""
    return (
        ACTIVE_TOOL_SCHEMA_TOKEN_RESERVE
        + _estimate_tokens(serialized_history.decode())
        + _estimate_tokens(user_prompt)
    )


def canvas_digest_statement(study_id: UUID):
    return (
        select(
            CanvasBlock.id,
            CanvasBlock.position,
            CanvasBlock.type,
            CanvasBlock.revision,
            CanvasBlock.status,
            CanvasBlock.semantic_label,
        )
        .where(CanvasBlock.study_id == study_id)
        .order_by(CanvasBlock.position)
    )


async def _pinned_block(
    session: AsyncSession,
    *,
    study_id: UUID,
    block_id: UUID | None,
) -> PinnedBlockPayload | None:
    if block_id is None:
        return None
    block = await session.scalar(
        select(CanvasBlock).where(
            CanvasBlock.id == block_id,
            CanvasBlock.study_id == study_id,
        )
    )
    if block is None:
        return None
    return PinnedBlockPayload(
        id=block.id,
        type=block.type,
        revision=block.revision,
        status=block.status,
        semantic_label=block.semantic_label,
        payload=cast(dict[str, object], block.payload),
        source_refs=tuple(cast(list[dict[str, object]], block.source_refs or [])),
    )


async def _topic_projection(session: AsyncSession, study: Study) -> TopicProjection | None:
    if study.topic_id is None:
        return None
    topic = await session.get(Topic, study.topic_id)
    if topic is None:
        return None
    plan = await session.scalar(
        select(Plan).where(Plan.topic_id == topic.id, Plan.status == "accepted").with_for_update(read=True)
    )
    if plan is None or plan.accepted_version is None:
        return TopicProjection(id=topic.id, goal=topic.goal)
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
    items = tuple(
        TopicPlanItemProjection(
            plan_item_id=item.plan_item_id,
            item_key=item.item_key,
            title=item.title,
            objective=item.objective,
            prerequisites=item.prerequisites,
            page_ranges=item.page_ranges,
            coverage=cast(
                Literal["not_started", "in_progress", "covered"],
                coverage.get(item.plan_item_id, "not_started"),
            ),
        )
        for item in snapshot.items
    )
    current_index = next(
        (index for index, item in enumerate(items) if item.plan_item_id == study.plan_item_id),
        None,
    )
    neighbors = ()
    current_assignment = None
    if current_index is not None:
        current_assignment = items[current_index]
        neighbors = tuple(
            TopicNeighborProjection(
                plan_item_id=item.plan_item_id,
                title=item.title,
                coverage=item.coverage,
            )
            for item in items[max(0, current_index - 1) : current_index + 2]
            if item.plan_item_id != current_assignment.plan_item_id
        )
    return TopicProjection(
        id=topic.id,
        goal=topic.goal,
        plan=TopicPlanProjection(
            id=plan.id,
            version=plan.accepted_version,
            title=snapshot.title,
            overview=snapshot.overview,
            items=items,
        ),
        current_assignment=current_assignment,
        neighbors=neighbors,
    )


async def _current_concept_keys(session: AsyncSession, study: Study) -> frozenset[str]:
    if study.plan_item_id is None:
        return frozenset()
    item_key = await session.scalar(select(PlanItem.item_key).where(PlanItem.id == study.plan_item_id))
    return frozenset({item_key}) if item_key is not None else frozenset()


async def _source_manifest(session: AsyncSession, study: Study) -> tuple[SourceManifestItem, ...]:
    ownership = [Source.study_id == study.id]
    if study.topic_id is not None:
        ownership.append(Source.topic_id == study.topic_id)
    rows = (
        await session.execute(
            select(Source.id, Source.filename, Source.status, Source.page_count)
            .where(
                Source.user_id == study.user_id,
                Source.deleted_at.is_(None),
                or_(*ownership),
            )
            .order_by(Source.created_at, Source.id)
        )
    ).all()
    return tuple(
        SourceManifestItem(
            id=source_id,
            filename=filename,
            status=status,
            page_count=page_count,
        )
        for source_id, filename, status, page_count in rows
    )


async def _grounding_omission(
    session: AsyncSession,
    study: Study,
    manifest: tuple[SourceManifestItem, ...],
    *,
    token_budget: int,
) -> tuple[int, tuple[GroundingOmittedPage, ...]]:
    if not any(item.status == "ready" for item in manifest):
        return 0, ()
    pack = await build_grounding_pack(session, study, token_budget=token_budget)
    return pack.omitted_pages, tuple(
        GroundingOmittedPage(source_id=source_id, page_number=number) for source_id, number in pack.omitted
    )


async def recent_tail_run_tokens(
    session: AsyncSession,
    *,
    study_id: UUID,
    summary_through_run_seq: int | None,
) -> tuple[tuple[int, int], ...]:
    """Return (run_seq, token estimate) per terminal post-summary run, oldest first.

    §4.5 compaction trigger: the projection tail is what actually grows, so its own
    character-based estimate — not whole-run provider usage — is the trigger signal.
    """
    rows = (
        await session.execute(
            select(
                Run.run_seq,
                Run.status,
                Run.model_messages,
                Run.schema_version,
                StudyMessage.content,
            )
            .outerjoin(
                StudyMessage,
                and_(StudyMessage.run_id == Run.id, StudyMessage.role == "user"),
            )
            .where(
                Run.study_id == study_id,
                Run.run_seq > (summary_through_run_seq or 0),
                # Cancelled/failed user turns are spliced into the next projection; if the
                # fold skipped them, summary_through_run_seq would jump past a turn the
                # summary never saw.
                Run.status.in_(_TERMINAL_RUN_STATUSES),
            )
            .order_by(Run.run_seq)
        )
    ).all()
    estimates: list[tuple[int, int]] = []
    for seq, status, payload, schema_version, user_content in rows:
        turn = _turn_from_run(
            status=status,
            payload=payload,
            schema_version=schema_version,
            user_content=user_content,
        )
        if turn is None:
            continue
        estimates.append((cast(int, seq), _estimate_tokens(json.dumps(turn, separators=(",", ":")))))
    return tuple(estimates)


async def _recent_turns(
    session: AsyncSession,
    *,
    study_id: UUID,
    run_seq: int,
    summary_through_run_seq: int | None,
) -> list[list[dict[str, object]]]:
    rows = (
        await session.execute(
            select(Run.status, Run.model_messages, Run.schema_version, StudyMessage.content)
            .outerjoin(
                StudyMessage,
                and_(StudyMessage.run_id == Run.id, StudyMessage.role == "user"),
            )
            .where(
                Run.study_id == study_id,
                Run.run_seq < run_seq,
                Run.run_seq > (summary_through_run_seq or 0),
                Run.status.in_(_TERMINAL_RUN_STATUSES),
            )
            .order_by(Run.run_seq.desc())
            .limit(RECENT_RUN_LIMIT)
        )
    ).all()
    selected: list[list[dict[str, object]]] = []
    selected_tokens = 0
    for status, payload, schema_version, user_content in rows:
        turn = _turn_from_run(
            status=status,
            payload=payload,
            schema_version=schema_version,
            user_content=user_content,
        )
        if turn is None:
            continue
        turn_tokens = _estimate_tokens(json.dumps(turn, separators=(",", ":")))
        if selected and selected_tokens + turn_tokens > RECENT_TURN_TOKEN_BUDGET:
            break
        selected.append(turn)
        selected_tokens += turn_tokens
    return selected


def _turn_from_run(
    *,
    status: str,
    payload: object,
    schema_version: int,
    user_content: str | None,
) -> list[dict[str, object]] | None:
    if schema_version != 1:
        raise RuntimeError(f"Unsupported run model_messages schema version: {schema_version}")
    if status == "completed":
        return bound_stale_tool_results(cast(list[dict[str, object]], payload))
    # Dead runs keep the learner's StudyMessage but not a framework log. Splicing only
    # completed model_messages would drop that turn from every later projection.
    if user_content is None:
        return None
    return _user_prompt_turn(user_content)


def bound_stale_tool_results(payload: list[dict[str, object]]) -> list[dict[str, object]]:
    messages = ModelMessagesTypeAdapter.validate_python(payload)
    changed = False
    bounded: list[ModelMessage] = []
    for message in messages:
        next_message = _bound_stale_tool_message(message)
        changed = changed or next_message is not message
        bounded.append(next_message)
    if not changed:
        return payload
    return cast(
        list[dict[str, object]],
        json.loads(ModelMessagesTypeAdapter.dump_json(bounded).decode()),
    )


def _bound_stale_tool_message(message: ModelMessage) -> ModelMessage:
    if not isinstance(message, (ModelRequest, ModelResponse)):
        return message
    parts = []
    changed = False
    for part in message.parts:
        if isinstance(part, ToolReturnPart):
            next_part = _bound_stale_tool_return(part)
        elif isinstance(part, ToolCallPart):
            next_part = _bound_stale_tool_call(part)
        else:
            next_part = part
        changed = changed or next_part is not part
        parts.append(next_part)
    if not changed:
        return message
    return replace(message, parts=parts)


def _bound_stale_tool_call(part: ToolCallPart) -> ToolCallPart:
    if part.tool_name not in _MEMORY_TOOL_NAMES:
        return part
    return replace(part, args=dict(_HISTORICAL_MEMORY_RESULT))


def _bound_stale_tool_return(part: ToolReturnPart) -> ToolReturnPart:
    if part.tool_name in _MEMORY_TOOL_NAMES:
        return replace(part, content=dict(_HISTORICAL_MEMORY_RESULT))
    if part.tool_name not in _STALE_TOOL_RETURN_NAMES:
        return part
    if _tool_content_chars(part.content) <= STALE_TOOL_RESULT_CHAR_LIMIT:
        return part
    return replace(part, content=dict(_TRUNCATED_STALE_TOOL_RESULT))


def _tool_content_chars(content: object) -> int:
    if isinstance(content, str):
        return len(content)
    return len(json.dumps(content, default=str, separators=(",", ":")))


def _user_prompt_turn(content: str) -> list[dict[str, object]]:
    return cast(
        list[dict[str, object]],
        json.loads(
            ModelMessagesTypeAdapter.dump_json(
                [ModelRequest(parts=[UserPromptPart(content=content)])]
            ).decode()
        ),
    )


def _projection_from_parts(
    *,
    snapshot: StudySnapshot,
    system_prompt: str,
    selected_turns: list[list[dict[str, object]]],
    user_prompt: str | None,
) -> StudyProjection:
    memory = render_tutor_learner_memory(
        snapshot.user_memory,
        snapshot.topic_memory,
        snapshot.memory_note_refs,
    )
    injected_context = f"<study_snapshot>{snapshot.model_dump_json()}</study_snapshot>"
    if memory:
        injected_context = f"{injected_context}\n{memory}"
    history: list[ModelMessage] = [
        ModelRequest(
            parts=[
                SystemPromptPart(system_prompt),
                SystemPromptPart(injected_context),
            ]
        )
    ]
    for turn in reversed(selected_turns):
        history.extend(ModelMessagesTypeAdapter.validate_python(turn))
    return StudyProjection(
        snapshot=snapshot,
        message_history=tuple(history),
        user_prompt=user_prompt,
    )


def _canvas_digest(rows: tuple[CanvasDigestRow, ...]) -> tuple[CanvasDigestEntry, ...]:
    annotated = _annotate_sections(rows)
    if len(annotated) <= CANVAS_COLLAPSE_THRESHOLD:
        return tuple(_digest_item(row, section) for row, section in annotated)
    split = len(annotated) - LATEST_CANVAS_BLOCK_COUNT
    collapsed = _collapse_stable_regions(annotated[:split])
    latest = tuple(_digest_item(row, section) for row, section in annotated[split:])
    return (*collapsed, *latest)


def _annotate_sections(
    rows: tuple[CanvasDigestRow, ...],
) -> tuple[tuple[CanvasDigestRow, str | None], ...]:
    section: str | None = None
    annotated: list[tuple[CanvasDigestRow, str | None]] = []
    for row in rows:
        if row[2] == "heading":
            section = row[5]
        annotated.append((row, section))
    return tuple(annotated)


def _collapse_stable_regions(
    rows: tuple[tuple[CanvasDigestRow, str | None], ...],
) -> tuple[CanvasDigestEntry, ...]:
    entries: list[CanvasDigestEntry] = []
    stable: list[tuple[CanvasDigestRow, str | None]] = []

    def flush() -> None:
        if not stable:
            return
        first, section = stable[0]
        last, _ = stable[-1]
        entries.append(
            CanvasSectionDigest(
                start_position=first[1],
                end_position=last[1],
                section=section,
                block_count=len(stable),
                block_types=tuple(dict.fromkeys(row[2] for row, _ in stable)),
                semantic_labels=tuple(row[5] for row, _ in stable),
            )
        )
        stable.clear()

    for row, section in rows:
        if row[4] == "active" and (not stable or stable[-1][1] == section):
            stable.append((row, section))
            continue
        flush()
        if row[4] == "active":
            stable.append((row, section))
        else:
            entries.append(_digest_item(row, section))
    flush()
    return tuple(entries)


def _digest_item(row: CanvasDigestRow, section: str | None) -> CanvasDigestItem:
    block_id, position, block_type, revision, status, semantic_label = row
    return CanvasDigestItem(
        id=block_id,
        position=position,
        type=block_type,
        revision=revision,
        status=status,
        section=section,
        semantic_label=semantic_label,
    )


def _memory_projection(note: LearnerNote) -> MemoryProjection:
    view = learner_note_view(note)
    return MemoryProjection(
        id=view.id,
        concept_key=view.concept_key,
        kind=view.kind,
        observation=view.observation,
        basis=view.basis,
        status=view.status,
    )


def _estimate_tokens(value: str) -> int:
    return (len(value) + 3) // 4
