import asyncio
import json
from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

import pytest
from pydantic import ValidationError
from pydantic_ai import UnexpectedModelBehavior
from pydantic_ai.messages import (
    ModelMessage,
    ModelRequest,
    ModelResponse,
    RetryPromptPart,
    TextPart,
    ToolCallPart,
    ToolReturnPart,
    UserPromptPart,
)
from pydantic_ai.models.function import AgentInfo, DeltaToolCall, FunctionModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.agents.composer.schemas import CanvasNeighborhood, CompositionReport
from app.agents.deps import (
    AgentServices,
    AppDeps,
    CancellationToken,
    CanvasDigestItem,
    CanvasRunState,
    CanvasSectionDigest,
    MemoryProjection,
    PinnedBlockPayload,
    SourceManifestItem,
    StudySnapshot,
    ToolAvailability,
    TopicPlanItemProjection,
    TopicPlanProjection,
    TopicProjection,
)
from app.agents.models import AgentModelBindings, ModelBinding
from app.agents.tutor.agent import OPENING_HEADING_CONSTRAINT, tutor_agent
from app.agents.tutor.schemas import CanvasInspectionError, CanvasRevisionPreview, ReviseCanvasArgs
from app.canvas.models import CanvasBlock
from app.canvas.schemas import IllustrationBlock
from app.canvas.service import CanvasInspectorService, queue_illustration
from app.core.models import User
from app.core.wake_channel import InMemoryStudyEventBus
from app.illustration.executor import PydanticIllustrationExecutor
from app.illustration.service import IllustrationJobService
from app.memory.service import MemoryService
from app.plans.service import CoverageService, PlanService
from app.runs.executor import (
    PydanticRunExecutor,
    RunExecutionContext,
    _current_user_prompt,
    _tool_return_count,
)
from app.runs.lifecycle import LifecycleCanvasPatchService, LifecycleIllustrationService
from app.runs.models import Run
from app.runs.tasks import RunControl
from app.sources.models import Source, SourcePage
from app.sources.service import SourceService
from app.sources.storage import AssetStorage
from app.studies.models import UNDETERMINED_LANGUAGE, Study
from app.studies.projection import StudyProjection

COMPLETION = {
    "schema_version": 1,
    "claimed_status": "completed",
    "claimed_block_ids": [],
    "claimed_failures": [],
    "addressed_objectives": ["Rewrote the requested block."],
}


class Seed:
    def __init__(
        self,
        *,
        user_id: UUID,
        study_id: UUID,
        run_id: UUID,
        source_id: UUID,
        block_ids: tuple[UUID, ...],
    ) -> None:
        self.user_id = user_id
        self.study_id = study_id
        self.run_id = run_id
        self.source_id = source_id
        self.block_ids = block_ids


def _factory(db_session: AsyncSession) -> async_sessionmaker[AsyncSession]:
    bind = db_session.bind
    assert bind is not None
    return async_sessionmaker(bind, expire_on_commit=False)


def _digest_for(seed: Seed) -> tuple[CanvasDigestItem, ...]:
    return tuple(
        CanvasDigestItem(
            id=block_id,
            position=position,
            type="text",
            revision=1,
            status="active",
            section=None,
            semantic_label=f"Block {position}",
        )
        for position, block_id in enumerate(seed.block_ids)
    )


def _services(
    factory: async_sessionmaker[AsyncSession],
    tmp_path: Any,
    *,
    grounding_token_budget: int = 12_000,
) -> AgentServices:
    bus = InMemoryStudyEventBus()
    return AgentServices(
        canvas=LifecycleCanvasPatchService(factory),
        canvas_inspector=CanvasInspectorService(factory),
        illustrations=LifecycleIllustrationService(factory),
        memory=MemoryService(session_factory=factory, wake_channel=bus),
        coverage=CoverageService(session_factory=factory, wake_channel=bus),
        plans=PlanService(session_factory=factory, wake_channel=bus),
        sources=SourceService(
            session_factory=factory,
            storage=AssetStorage(str(tmp_path)),
            grounding_token_budget=grounding_token_budget,
        ),
    )


def _deps(
    seed: Seed,
    services: AgentServices,
    composer: FunctionModel,
    *,
    language: str = "en",
    user_memory: tuple[MemoryProjection, ...] = (),
    topic: TopicProjection | None = None,
    source_manifest: tuple[SourceManifestItem, ...] | None = None,
    has_source: bool = True,
    pinned_block: PinnedBlockPayload | None = None,
    current_learner_request: str | None = "Revise the selected blocks.",
    canvas_digest: tuple[CanvasDigestItem | CanvasSectionDigest, ...] = (),
) -> AppDeps:
    return AppDeps(
        study=StudySnapshot(
            study_id=seed.study_id,
            user_id=seed.user_id,
            topic_id=None,
            title="Revise path",
            language=language,
            canvas_version=len(seed.block_ids),
            current_date=datetime.now(UTC).date(),
            thread_summary=None,
            source_manifest=(
                source_manifest
                if source_manifest is not None
                else (
                    SourceManifestItem(id=seed.source_id, filename="deck.pptx", status="ready", page_count=2),
                )
            ),
            user_memory=user_memory,
            topic_memory=(),
            topic=topic,
            canvas_digest=canvas_digest,
            interaction_signals=(),
            pinned_block=pinned_block,
        ),
        services=services,
        run_id=seed.run_id,
        cancellation=CancellationToken(asyncio.Event(), asyncio.Event()),
        event_emitter=InMemoryStudyEventBus(),
        composer_model=ModelBinding(model=composer, settings={"thinking": "low"}),
        planner_model=ModelBinding(model=composer, settings={"thinking": "xhigh"}),
        canvas=CanvasRunState(expected_canvas_version=len(seed.block_ids)),
        tool_availability=ToolAvailability(topic_id=None, has_source=has_source),
        current_learner_request=current_learner_request,
    )


async def _seed(factory: async_sessionmaker[AsyncSession], *, block_count: int = 4) -> Seed:
    async with factory() as session, session.begin():
        user = User()
        session.add(user)
        await session.flush()
        study = Study(
            user_id=user.id,
            topic_id=None,
            title="Revise path",
            language="en",
            canvas_version=block_count,
            last_activity_at=datetime.now(UTC),
        )
        session.add(study)
        await session.flush()
        run = Run(
            study_id=study.id,
            run_seq=1,
            trigger="message",
            status="running",
            model_messages=[],
            schema_version=1,
        )
        source = Source(
            user_id=user.id,
            study_id=study.id,
            filename="deck.pptx",
            storage_key="deck",
            mime="application/vnd.openxmlformats-officedocument.presentationml.presentation",
            bytes=1,
            content_hash="hash",
            status="ready",
            page_count=2,
            token_count=20,
        )
        session.add_all([run, source])
        await session.flush()
        session.add_all(
            [
                SourcePage(
                    source_id=source.id,
                    number=number,
                    title=f"Slide {number}",
                    text=f"Deck page {number} explains photosynthesis.",
                    token_count=10,
                )
                for number in (1, 2)
            ]
        )
        blocks = [
            CanvasBlock(
                study_id=study.id,
                position=position,
                type="text",
                revision=1,
                status="active",
                semantic_label=f"Block {position}",
                payload={"content": f"Original block {position}.", "style": "default"},
                source_refs=(
                    [{"source_id": str(source.id), "page_number": 2}] if position == block_count - 1 else None
                ),
            )
            for position in range(block_count)
        ]
        session.add_all(blocks)
        await session.flush()
        return Seed(
            user_id=user.id,
            study_id=study.id,
            run_id=run.id,
            source_id=source.id,
            block_ids=tuple(block.id for block in blocks),
        )


def _composer_capture(
    captured: list[dict[str, Any]],
    prompts: list[str] | None = None,
) -> FunctionModel:
    def composer_fn(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        prompt = _current_user_prompt(messages) or "{}"
        if prompts is not None:
            prompts.append(prompt)
        captured.append(json.loads(prompt.split("\n<learner_memory>", 1)[0]))
        return ModelResponse(
            parts=[ToolCallPart(tool_name=info.output_tools[0].name, tool_call_id="done", args=COMPLETION)]
        )

    return FunctionModel(composer_fn)


def _tutor_revising(
    *block_ids: UUID,
    source_policy: str = "grounded",
) -> FunctionModel:
    def tutor_fn(messages: list[ModelMessage], _: AgentInfo) -> ModelResponse:
        count = _tool_return_count(messages, "revise_canvas")
        if count < 2:
            return ModelResponse(
                parts=[
                    ToolCallPart(
                        tool_name="revise_canvas",
                        tool_call_id=f"revise-{count}",
                        args={
                            "revision": {
                                "block_ids": [str(block_id) for block_id in block_ids],
                                "source_policy": source_policy,
                            }
                        },
                    )
                ]
            )
        return ModelResponse(parts=[TextPart("Rewritten.")])

    return FunctionModel(tutor_fn)


async def test_small_study_canvas_tools_offer_only_exact_current_ids(
    db_session: AsyncSession, tmp_path
) -> None:
    factory = _factory(db_session)
    seed = await _seed(factory, block_count=3)
    digest = _digest_for(seed)
    schemas: dict[str, dict[str, Any]] = {}

    def tutor_fn(_messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        schemas.update(
            (tool.name, tool.parameters_json_schema)
            for tool in info.function_tools
            if tool.name in {"inspect_canvas", "revise_canvas"}
        )
        return ModelResponse(parts=[TextPart("I will inspect before editing.")])

    await tutor_agent.run(
        "Clarify the middle block.",
        deps=_deps(
            seed,
            _services(factory, tmp_path),
            _composer_replacing(1)[0],
            canvas_digest=digest,
        ),
        model=FunctionModel(tutor_fn),
    )

    exact_ids = [str(block_id) for block_id in seed.block_ids]
    hybrid_id = f"{str(seed.block_ids[0])[:14]}{str(seed.block_ids[1])[14:]}"
    assert hybrid_id not in exact_ids
    for schema in schemas.values():
        choices = schema["properties"]["block_ids"]["items"]["enum"]
        assert choices == exact_ids
        assert hybrid_id not in choices


async def test_empty_canvas_exposes_newly_appended_id_on_next_model_step(
    db_session: AsyncSession, tmp_path
) -> None:
    factory = _factory(db_session)
    seed = await _seed(factory, block_count=0)
    deps = _deps(seed, _services(factory, tmp_path), _composer_replacing(1)[0])
    schemas: list[dict[str, dict[str, Any]]] = []

    def tutor_fn(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        schemas.append(
            {
                tool.name: tool.parameters_json_schema
                for tool in info.function_tools
                if tool.name in {"inspect_canvas", "revise_canvas"}
            }
        )
        if _tool_return_count(messages, "quick_block") == 0:
            return ModelResponse(
                parts=[
                    ToolCallPart(
                        tool_name="quick_block",
                        tool_call_id="new-block",
                        args={"block": {"type": "text", "content": "A brief note."}},
                    )
                ]
            )
        return ModelResponse(parts=[TextPart("The note is on the canvas.")])

    await tutor_agent.run("Add a brief note.", deps=deps, model=FunctionModel(tutor_fn))

    assert len(schemas) == 2
    assert len(deps.canvas.committed) == 1
    new_id = str(deps.canvas.committed[0].result.blocks[0].id)
    for name in ("inspect_canvas", "revise_canvas"):
        assert "enum" not in schemas[0][name]["properties"]["block_ids"]["items"]
        assert schemas[1][name]["properties"]["block_ids"]["items"]["enum"] == [new_id]


async def test_queued_illustration_id_enters_next_canvas_tool_schema(
    db_session: AsyncSession, tmp_path
) -> None:
    factory = _factory(db_session)
    seed = await _seed(factory, block_count=3)
    digest = _digest_for(seed)
    schemas: list[dict[str, dict[str, Any]]] = []

    def composer_fn(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        if _tool_return_count(messages, "queue_illustration") == 0:
            return ModelResponse(
                parts=[
                    ToolCallPart(
                        tool_name="queue_illustration",
                        tool_call_id="new-drawing",
                        args={
                            "request": {
                                "schema_version": 1,
                                "title": "Concept drawing",
                                "alt_text": "A drawing of the concept.",
                                "description": "Show the relationship.",
                                "intuition": "Two connected shapes.",
                                "audience": {"level": "mixed", "language": "en"},
                                "constraints": [],
                            },
                            "fallback": {"type": "text", "content": "The shapes are connected."},
                        },
                    )
                ]
            )
        return ModelResponse(
            parts=[ToolCallPart(tool_name=info.output_tools[0].name, tool_call_id="done", args=COMPLETION)]
        )

    def tutor_fn(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        schemas.append(
            {
                tool.name: tool.parameters_json_schema
                for tool in info.function_tools
                if tool.name in {"inspect_canvas", "revise_canvas"}
            }
        )
        if _tool_return_count(messages, "compose_canvas") == 0:
            return ModelResponse(
                parts=[
                    ToolCallPart(
                        tool_name="compose_canvas",
                        tool_call_id="drawing",
                        args={
                            "brief": {
                                "schema_version": 1,
                                "objective": "Add a concept drawing.",
                                "depth": "standard",
                                "audience": {"level": "mixed", "language": "en"},
                                "constraints": [],
                                "style_contract": [],
                                "block_count": {"minimum": 3, "maximum": 3},
                                "plan_item": None,
                                "focus_blocks": [],
                                "source_policy": "general_knowledge",
                            }
                        },
                    )
                ]
            )
        return ModelResponse(parts=[TextPart("The drawing is queued.")])

    deps = _deps(seed, _services(factory, tmp_path), FunctionModel(composer_fn), canvas_digest=digest)
    await tutor_agent.run("Add a concept drawing.", deps=deps, model=FunctionModel(tutor_fn))

    assert len(schemas) == 2
    assert len(deps.canvas.queued_illustration_ids) == 1
    expected = {str(block_id) for block_id in (*seed.block_ids, *deps.canvas.queued_illustration_ids)}
    for name in ("inspect_canvas", "revise_canvas"):
        assert set(schemas[1][name]["properties"]["block_ids"]["items"]["enum"]) == expected


async def test_unpinned_revision_previews_old_targets_and_both_neighbors_without_mutation(
    db_session: AsyncSession, tmp_path
) -> None:
    factory = _factory(db_session)
    seed = await _seed(factory, block_count=72)
    heading_id, target_id, later_id = seed.block_ids[19:22]
    async with factory() as session:
        heading = await session.get(CanvasBlock, heading_id)
        assert heading is not None
        heading.type = "heading"
        heading.payload = {"level": 2, "text": "Earlier section"}
        await session.commit()

    captured: list[dict[str, Any]] = []
    previews: list[CanvasRevisionPreview] = []
    deps = _deps(seed, _services(factory, tmp_path), _composer_capture(captured))

    def tutor_fn(messages: list[ModelMessage], _: AgentInfo) -> ModelResponse:
        if _tool_return_count(messages, "revise_canvas") == 0:
            return ModelResponse(
                parts=[
                    ToolCallPart(
                        tool_name="revise_canvas",
                        tool_call_id="preview",
                        args={
                            "revision": {
                                "block_ids": [str(target_id)],
                                "source_policy": "general_knowledge",
                            }
                        },
                    )
                ]
            )
        previews.append(_latest_revision_preview(messages))
        return ModelResponse(parts=[TextPart("I need to choose the affected blocks.")])

    await tutor_agent.run("Clarify this section.", deps=deps, model=FunctionModel(tutor_fn))

    assert len(previews) == 1
    preview = previews[0]
    assert preview.mutation == "none"
    assert preview.requested_block_ids == (target_id,)
    assert len(preview.blocks) == 10
    assert {heading_id, target_id, later_id} <= {block.id for block in preview.blocks}
    assert (
        next(block for block in preview.blocks if block.id == heading_id).payload["text"] == "Earlier section"
    )
    assert next(block for block in preview.blocks if block.id == later_id).payload["content"]
    assert captured == []
    assert deps.canvas.committed == []
    async with factory() as session:
        target = await session.get(CanvasBlock, target_id)
        study = await session.get(Study, seed.study_id)
    assert target is not None and target.revision == 1
    assert study is not None and study.canvas_version == 72


async def test_collapsed_canvas_keeps_older_block_read_and_revision_access(
    db_session: AsyncSession, tmp_path
) -> None:
    factory = _factory(db_session)
    seed = await _seed(factory, block_count=72)
    older_id = seed.block_ids[19]
    digest: tuple[CanvasDigestItem | CanvasSectionDigest, ...] = (
        CanvasSectionDigest(
            start_position=0,
            end_position=59,
            section="Earlier lesson",
            block_count=60,
            block_types=("text",),
            semantic_labels=("Earlier material",),
        ),
        *(
            CanvasDigestItem(
                id=block_id,
                position=position,
                type="text",
                revision=1,
                status="active",
                section="Recent lesson",
                semantic_label=f"Block {position}",
            )
            for position, block_id in enumerate(seed.block_ids[60:], start=60)
        ),
    )
    schemas: list[dict[str, dict[str, Any]]] = []
    inspections: list[Any] = []
    reports: list[dict[str, Any]] = []

    def tutor_fn(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        schemas.append(
            {
                tool.name: tool.parameters_json_schema
                for tool in info.function_tools
                if tool.name in {"inspect_canvas", "revise_canvas"}
            }
        )
        if _tool_return_count(messages, "inspect_canvas") == 0:
            return ModelResponse(
                parts=[
                    ToolCallPart(
                        tool_name="inspect_canvas",
                        tool_call_id="older-read",
                        args={"request": {"block_ids": [str(older_id)]}},
                    )
                ]
            )
        if _tool_return_count(messages, "revise_canvas") < 2:
            return ModelResponse(
                parts=[
                    ToolCallPart(
                        tool_name="revise_canvas",
                        tool_call_id=f"older-revise-{_tool_return_count(messages, 'revise_canvas')}",
                        args={
                            "revision": {
                                "block_ids": [str(older_id)],
                                "source_policy": "general_knowledge",
                            }
                        },
                    )
                ]
            )
        inspections.extend(
            part.content
            for message in messages
            if isinstance(message, ModelRequest)
            for part in message.parts
            if isinstance(part, ToolReturnPart) and part.tool_name == "inspect_canvas"
        )
        reports.append(_latest_report(messages))
        return ModelResponse(parts=[TextPart("The older block was revised.")])

    await tutor_agent.run(
        "Clarify that earlier block.",
        deps=_deps(seed, _services(factory, tmp_path), _composer_replacing(1)[0], canvas_digest=digest),
        model=FunctionModel(tutor_fn),
    )

    assert inspections and inspections[0].blocks[0].id == older_id
    assert reports[0]["status"] == "completed"
    assert reports[0]["block_ids"] == [str(older_id)]
    for step in schemas:
        for name in ("inspect_canvas", "revise_canvas"):
            assert "enum" not in step[name]["properties"]["block_ids"]["items"]


async def test_previewed_neighbor_can_be_selected_without_rewriting_unrelated_quiz(
    db_session: AsyncSession, tmp_path
) -> None:
    factory = _factory(db_session)
    seed = await _seed(factory, block_count=5)
    async with factory() as session:
        quiz = await session.get(CanvasBlock, seed.block_ids[3])
        assert quiz is not None
        quiz.type = "quiz"
        quiz.payload = {"question": "Try this?", "quiz_type": "open"}
        await session.commit()
    previewed: list[CanvasRevisionPreview] = []
    reports: list[dict[str, Any]] = []
    choices: list[set[str]] = []

    def tutor_fn(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        revision_tool = next(tool for tool in info.function_tools if tool.name == "revise_canvas")
        choices.append(set(revision_tool.parameters_json_schema["properties"]["block_ids"]["items"]["enum"]))
        count = _tool_return_count(messages, "revise_canvas")
        if count == 1:
            previewed.append(_latest_revision_preview(messages))
        if count < 2:
            ids = seed.block_ids[1:2] if count == 0 else seed.block_ids[1:3]
            return ModelResponse(
                parts=[
                    ToolCallPart(
                        tool_name="revise_canvas",
                        tool_call_id=f"revision-{count}",
                        args={
                            "revision": {
                                "block_ids": [str(block_id) for block_id in ids],
                                "source_policy": "general_knowledge",
                            }
                        },
                    )
                ]
            )
        reports.append(_latest_report(messages))
        return ModelResponse(parts=[TextPart("The two steps were revised.")])

    await tutor_agent.run(
        "Clarify these steps.",
        deps=_deps(
            seed,
            _services(factory, tmp_path),
            _composer_replacing(2)[0],
            canvas_digest=_digest_for(seed),
        ),
        model=FunctionModel(tutor_fn),
    )

    assert {seed.block_ids[1], seed.block_ids[2], seed.block_ids[3]} <= {
        block.id for block in previewed[0].blocks
    }
    assert reports[0]["status"] == "completed"
    assert set(reports[0]["block_ids"]) == {str(seed.block_ids[1]), str(seed.block_ids[2])}
    assert all({str(seed.block_ids[1]), str(seed.block_ids[2])} <= step for step in choices)
    async with factory() as session:
        rows = [await session.get(CanvasBlock, block_id) for block_id in seed.block_ids]
    assert [row.revision for row in rows if row is not None] == [1, 2, 2, 1, 1]


async def test_a_canvas_change_requires_a_fresh_revision_preview(db_session: AsyncSession, tmp_path) -> None:
    factory = _factory(db_session)
    seed = await _seed(factory)
    previews: list[CanvasRevisionPreview] = []

    def tutor_fn(messages: list[ModelMessage], _: AgentInfo) -> ModelResponse:
        count = _tool_return_count(messages, "revise_canvas")
        if count < 3:
            return ModelResponse(
                parts=[
                    ToolCallPart(
                        tool_name="revise_canvas",
                        tool_call_id=f"revision-{count}",
                        args={
                            "revision": {
                                "block_ids": [str(seed.block_ids[0])],
                                "source_policy": "general_knowledge",
                            }
                        },
                    )
                ]
            )
        previews.append(_latest_revision_preview(messages))
        return ModelResponse(parts=[TextPart("I need the current scope before revising again.")])

    await tutor_agent.run(
        "Clarify this.",
        deps=_deps(seed, _services(factory, tmp_path), _composer_replacing(1)[0]),
        model=FunctionModel(tutor_fn),
    )

    assert len(previews) == 1
    assert previews[0].mutation == "none"
    assert previews[0].blocks[0].revision == 2
    async with factory() as session:
        block = await session.get(CanvasBlock, seed.block_ids[0])
    assert block is not None and block.revision == 2


async def test_unpreviewed_and_foreign_revision_ids_never_reach_composer(
    db_session: AsyncSession, tmp_path
) -> None:
    factory = _factory(db_session)
    seed = await _seed(factory, block_count=12)
    foreign = await _seed(factory)
    captured: list[dict[str, Any]] = []
    previews: list[CanvasRevisionPreview] = []
    errors: list[CanvasInspectionError] = []

    def tutor_fn(messages: list[ModelMessage], _: AgentInfo) -> ModelResponse:
        count = _tool_return_count(messages, "revise_canvas")
        if count == 1:
            previews.append(_latest_revision_preview(messages))
        if count == 2:
            previews.append(_latest_revision_preview(messages))
        if count < 3:
            ids = (
                (seed.block_ids[0],)
                if count == 0
                else (seed.block_ids[0], seed.block_ids[11])
                if count == 1
                else (seed.block_ids[0], foreign.block_ids[0])
            )
            return ModelResponse(
                parts=[
                    ToolCallPart(
                        tool_name="revise_canvas",
                        tool_call_id=f"revision-{count}",
                        args={
                            "revision": {
                                "block_ids": [str(block_id) for block_id in ids],
                                "source_policy": "general_knowledge",
                            }
                        },
                    )
                ]
            )
        errors.extend(
            part.content
            for message in messages
            if isinstance(message, ModelRequest)
            for part in message.parts
            if isinstance(part, ToolReturnPart) and isinstance(part.content, CanvasInspectionError)
        )
        return ModelResponse(parts=[TextPart("No revision was committed.")])

    await tutor_agent.run(
        "Clarify this.",
        deps=_deps(seed, _services(factory, tmp_path), _composer_capture(captured)),
        model=FunctionModel(tutor_fn),
    )

    assert seed.block_ids[11] not in {block.id for block in previews[0].blocks}
    assert previews[1].mutation == "none"
    assert seed.block_ids[11] in {block.id for block in previews[1].blocks}
    assert errors[0].code == "unknown_canvas_block"
    assert errors[0].detail == {"block_ids": [str(foreign.block_ids[0])]}
    assert captured == []


async def test_a_revision_of_a_cited_block_can_send_strict_sources(
    db_session: AsyncSession, tmp_path
) -> None:
    factory = _factory(db_session)
    seed = await _seed(factory)
    services = _services(factory, tmp_path)
    cited_block_id = seed.block_ids[-1]

    captured: list[dict[str, Any]] = []
    await tutor_agent.run(
        "Stay inside my deck and simplify this.",
        deps=_deps(seed, services, _composer_capture(captured)),
        model=_tutor_revising(cited_block_id, source_policy="strict_sources"),
    )

    assert captured
    assert captured[0]["source_policy"] == "strict_sources", (
        "a Tutor-chosen strict_sources rewrite must reach the Composer as strict_sources, not as "
        f"an inferred grounded: {captured[0]['source_policy']}"
    )
    assert {page["source_ref"]["page_number"] for page in captured[0]["grounding"]} == {1, 2}, (
        "strict_sources still needs the pages behind the citation, or the Composer has nothing to author"
    )


async def test_revision_keeps_the_current_assignment_and_accepted_constraints(
    db_session: AsyncSession, tmp_path
) -> None:
    factory = _factory(db_session)
    seed = await _seed(factory)
    services = _services(factory, tmp_path)
    assignment = TopicPlanItemProjection(
        plan_item_id=uuid4(),
        item_key="photosynthesis",
        title="Photosynthesis",
        objective="Explain how light becomes chemical energy.",
        prerequisites=(),
        page_ranges=(),
        coverage="in_progress",
    )
    topic = TopicProjection(
        id=uuid4(),
        goal="Understand biology",
        plan=TopicPlanProjection(
            id=uuid4(),
            version=1,
            title="Biology",
            overview="Learn the essentials.",
            constraints=("Use concrete examples.",),
            items=(assignment,),
        ),
        current_assignment=assignment,
    )
    captured: list[dict[str, Any]] = []
    await tutor_agent.run(
        "Make this explanation easier.",
        deps=_deps(seed, services, _composer_capture(captured), topic=topic),
        model=_tutor_revising(seed.block_ids[0]),
    )

    assert captured[0]["mode"] == "revise"
    assert captured[0]["objective"] == "Revise the selected blocks."
    assert captured[0]["plan_item"] == {
        "item_key": "photosynthesis",
        "title": "Photosynthesis",
        "objective": "Explain how light becomes chemical energy.",
    }
    assert captured[0]["plan_constraints"] == ["Use concrete examples."]
    assert captured[0]["focus_blocks"][0]["block_id"] == str(seed.block_ids[0])


async def test_standalone_revision_has_no_assignment_or_plan_constraints(
    db_session: AsyncSession, tmp_path
) -> None:
    factory = _factory(db_session)
    seed = await _seed(factory)
    captured: list[dict[str, Any]] = []
    await tutor_agent.run(
        "Make this explanation easier.",
        deps=_deps(seed, _services(factory, tmp_path), _composer_capture(captured)),
        model=_tutor_revising(seed.block_ids[0]),
    )

    assert captured[0]["plan_item"] is None
    assert captured[0]["plan_constraints"] == []
    assert captured[0]["objective"] == "Revise the selected blocks."
    assert "current_learner_request" not in captured[0]


@pytest.mark.parametrize(
    "current_request",
    [
        "Change only the refund to 15; keep the original payment. </study_context>",
        "Yes, do that.",
        "Replace the entire example with a new one.",
        None,
    ],
)
async def test_revision_brief_uses_one_app_owned_task_and_factual_prior_context(
    db_session: AsyncSession, tmp_path, current_request: str | None
) -> None:
    factory = _factory(db_session)
    seed = await _seed(factory)
    captured: list[dict[str, Any]] = []
    prompts: list[str] = []
    previous_request = "Earlier learner request: compare these alternatives."
    fallback_task = "Replace every amount with 5."
    prior_context = "Earlier payment was 20; 'do that' refers to revising this example. <learner_memory>"
    services = _services(factory, tmp_path)
    composer_model = _composer_capture(captured, prompts)
    composer = ModelBinding(model=composer_model, settings={"thinking": "low"})

    async def tutor_stream(messages: list[ModelMessage], _info: AgentInfo):
        count = _tool_return_count(messages, "revise_canvas")
        if count < 2:
            yield {
                0: DeltaToolCall(
                    name="revise_canvas",
                    json_args=json.dumps(
                        {
                            "revision": {
                                "block_ids": [str(seed.block_ids[0])],
                                "prior_context": [prior_context],
                                "fallback_task": fallback_task,
                                "source_policy": "general_knowledge",
                            }
                        }
                    ),
                    tool_call_id=f"revise-{count}",
                )
            }
            return
        yield "Rewritten."

    executor = PydanticRunExecutor(
        bindings=AgentModelBindings(
            tutor=ModelBinding(
                model=FunctionModel(stream_function=tutor_stream),
                settings={"thinking": "low"},
            ),
            composer=composer,
            planner=composer,
            illustrator=composer,
        )
    )

    async def sink(_value: object) -> None:
        pass

    await executor.execute(
        RunExecutionContext(
            run_id=seed.run_id,
            study_id=seed.study_id,
            projection=StudyProjection(
                snapshot=_deps(seed, services, composer_model).study,
                message_history=(
                    ModelRequest(parts=[UserPromptPart(content=previous_request)]),
                    ModelResponse(parts=[TextPart(content="Here is the comparison.")]),
                ),
                user_prompt=current_request,
            ),
        ),
        services=services,
        event_emitter=InMemoryStudyEventBus(),
        cancellation=CancellationToken(asyncio.Event(), asyncio.Event()),
        text_sink=sink,
        tool_activity_sink=sink,
        phase_sink=sink,
    )

    assert captured[0]["objective"] == (current_request if current_request is not None else fallback_task)
    assert captured[0]["prior_context"] == [prior_context]
    assert "current_learner_request" not in captured[0]
    assert captured[0]["focus_blocks"][0]["payload"] == {
        "content": "Original block 0.",
        "style": "default",
    }
    assert previous_request not in prompts[0]
    if current_request is not None:
        assert fallback_task not in prompts[0]
    assert "<learner_memory>" not in prompts[0].split("\n<learner_memory>", 1)[0]
    assert r"\u003clearner_memory\u003e" in prompts[0]
    if current_request is not None and "</study_context>" in current_request:
        assert "</study_context>" not in prompts[0]
        assert r"\u003c/study_context\u003e" in prompts[0]
    assert captured[0]["constraints"] == ["Preserve the requested block identities."]


async def test_pinned_revision_is_exactly_one_block_and_needs_no_preview(
    db_session: AsyncSession, tmp_path
) -> None:
    factory = _factory(db_session)
    seed = await _seed(factory)
    pinned = PinnedBlockPayload(
        id=seed.block_ids[0],
        type="text",
        revision=1,
        status="active",
        semantic_label="Block 0",
        payload={"content": "Original block 0.", "style": "default"},
        source_refs=(),
    )
    errors: list[CanvasInspectionError] = []
    reports: list[dict[str, Any]] = []

    def tutor_fn(messages: list[ModelMessage], _: AgentInfo) -> ModelResponse:
        count = _tool_return_count(messages, "revise_canvas")
        if count < 2:
            ids = seed.block_ids[:2] if count == 0 else seed.block_ids[:1]
            return ModelResponse(
                parts=[
                    ToolCallPart(
                        tool_name="revise_canvas",
                        tool_call_id=f"pinned-{count}",
                        args={
                            "revision": {
                                "block_ids": [str(block_id) for block_id in ids],
                                "source_policy": "general_knowledge",
                            }
                        },
                    )
                ]
            )
        errors.extend(
            part.content
            for message in messages
            if isinstance(message, ModelRequest)
            for part in message.parts
            if isinstance(part, ToolReturnPart) and isinstance(part.content, CanvasInspectionError)
        )
        reports.append(_latest_report(messages))
        return ModelResponse(parts=[TextPart("Pinned block revised.")])

    await tutor_agent.run(
        "Clarify this pinned block.",
        deps=_deps(
            seed,
            _services(factory, tmp_path),
            _composer_replacing(1)[0],
            pinned_block=pinned,
            canvas_digest=_digest_for(seed),
        ),
        model=FunctionModel(tutor_fn),
    )

    assert [error.code for error in errors] == ["pinned_revision_scope"]
    assert reports[0]["status"] == "completed"
    assert reports[0]["block_ids"] == [str(seed.block_ids[0])]
    async with factory() as session:
        first = await session.get(CanvasBlock, seed.block_ids[0])
        second = await session.get(CanvasBlock, seed.block_ids[1])
    assert first is not None and first.revision == 2
    assert second is not None and second.revision == 1


async def test_the_composer_can_inspect_the_canvas_it_authors_into(
    db_session: AsyncSession, tmp_path
) -> None:
    factory = _factory(db_session)
    seed = await _seed(factory, block_count=3)
    other = await _seed(factory, block_count=2)
    services = _services(factory, tmp_path)
    seen_tools: list[set[str]] = []
    schemas: list[dict[str, Any]] = []
    neighborhoods: list[CanvasNeighborhood] = []

    def composer_fn(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        seen_tools.append({tool.name for tool in info.function_tools})
        schemas.extend(
            tool.parameters_json_schema for tool in info.function_tools if tool.name == "inspect_canvas"
        )
        if _tool_return_count(messages, "inspect_canvas") == 0:
            return ModelResponse(
                parts=[ToolCallPart(tool_name="inspect_canvas", tool_call_id="look", args={})]
            )
        neighborhoods.append(_latest_inspection(messages))
        return ModelResponse(
            parts=[ToolCallPart(tool_name=info.output_tools[0].name, tool_call_id="done", args=COMPLETION)]
        )

    deps = _deps(seed, services, FunctionModel(composer_fn))
    await tutor_agent.run(
        "Simplify the middle block.",
        deps=deps,
        model=_tutor_revising(seed.block_ids[1]),
    )

    assert seen_tools and "inspect_canvas" in seen_tools[0]
    assert not schemas[0].get("properties"), "the application scopes the read; the model picks nothing"
    blocks = neighborhoods[0].blocks
    assert [block.block_id for block in blocks] == list(seed.block_ids[:2]), (
        "the neighborhood ends at the composition's landing point"
    )
    assert not {block.block_id for block in blocks} & set(other.block_ids), (
        "the read is scoped to the Composer's own study"
    )


def _latest_inspection(messages: list[ModelMessage]) -> CanvasNeighborhood:
    for message in reversed(messages):
        if not isinstance(message, ModelRequest):
            continue
        for part in reversed(message.parts):
            if isinstance(part, ToolReturnPart) and part.tool_name == "inspect_canvas":
                assert isinstance(part.content, CanvasNeighborhood)
                return part.content
    raise AssertionError("inspect_canvas never returned")


async def test_a_revision_is_grounded_only_in_the_sources_it_cites(
    db_session: AsyncSession, tmp_path
) -> None:
    factory = _factory(db_session)
    seed = await _seed(factory)
    services = _services(factory, tmp_path)

    # A second ready deck the revised block does not cite. The grounding budget truncates on
    # overflow, so an unrelated deck sharing the pack can crowd out the very page the citation
    # points at -- which would leave the Composer grounded in name and unable to keep the ref.
    async with factory() as session:
        other = Source(
            user_id=seed.user_id,
            study_id=seed.study_id,
            filename="unrelated.pptx",
            storage_key="unrelated",
            mime="application/vnd.openxmlformats-officedocument.presentationml.presentation",
            bytes=1,
            content_hash="other-hash",
            status="ready",
            page_count=2,
            token_count=20,
        )
        session.add(other)
        await session.flush()
        session.add_all(
            [
                SourcePage(
                    source_id=other.id,
                    number=number,
                    title=f"Unrelated {number}",
                    text=f"Unrelated page {number} is about mitosis.",
                    token_count=10,
                )
                for number in (1, 2)
            ]
        )
        await session.commit()

    captured: list[dict[str, Any]] = []
    await tutor_agent.run(
        "Simplify the cited block.",
        deps=_deps(seed, services, _composer_capture(captured)),
        model=_tutor_revising(seed.block_ids[-1]),
    )

    assert captured
    grounded_sources = {page["source_ref"]["source_id"] for page in captured[0]["grounding"]}
    assert grounded_sources == {str(seed.source_id)}, (
        "a revision must be grounded in the sources its focus blocks cite, and no others"
    )


async def test_a_revision_keeps_the_cited_page_when_the_grounding_budget_truncates(
    db_session: AsyncSession, tmp_path
) -> None:
    factory = _factory(db_session)
    seed = await _seed(factory)
    services = _services(factory, tmp_path, grounding_token_budget=1)
    captured: list[dict[str, Any]] = []

    await tutor_agent.run(
        "Simplify the cited block.",
        deps=_deps(seed, services, _composer_capture(captured)),
        model=_tutor_revising(seed.block_ids[-1]),
    )

    assert captured
    assert captured[0]["grounding_omitted_pages"] >= 1, (
        "the budget must actually truncate, or this does not test the pin"
    )
    cited_pages = {
        (page["source_ref"]["source_id"], page["source_ref"]["page_number"])
        for page in captured[0]["grounding"]
    }
    assert (str(seed.source_id), 2) in cited_pages, (
        "the page behind the citation must still reach the Composer after truncation"
    )


def _tutor_composing(brief: dict[str, Any]) -> FunctionModel:
    def tutor_fn(messages: list[ModelMessage], _: AgentInfo) -> ModelResponse:
        if _tool_return_count(messages, "compose_canvas") == 0 and not _retry_texts(messages):
            return ModelResponse(
                parts=[ToolCallPart(tool_name="compose_canvas", tool_call_id="c", args={"brief": brief})]
            )
        return ModelResponse(parts=[TextPart("Done.")])

    return FunctionModel(tutor_fn)


def _tutor_recording_language_then_composing(brief: dict[str, Any], *, observation: str) -> FunctionModel:
    def tutor_fn(messages: list[ModelMessage], _: AgentInfo) -> ModelResponse:
        if _tool_return_count(messages, "remember_note") == 0:
            return ModelResponse(
                parts=[
                    ToolCallPart(
                        tool_name="remember_note",
                        tool_call_id="lang",
                        args={
                            "note": {
                                "scope": "user",
                                "kind": "preference",
                                "concept_key": "language",
                                "observation": observation,
                                "basis": "stated",
                            }
                        },
                    )
                ]
            )
        if _tool_return_count(messages, "compose_canvas") == 0 and not _retry_texts(messages):
            return ModelResponse(
                parts=[ToolCallPart(tool_name="compose_canvas", tool_call_id="c", args={"brief": brief})]
            )
        return ModelResponse(parts=[TextPart("Done.")])

    return FunctionModel(tutor_fn)


def _retry_texts(messages: list[ModelMessage]) -> list[str]:
    return [
        str(part.content)
        for message in messages
        if isinstance(message, ModelRequest)
        for part in message.parts
        if isinstance(part, RetryPromptPart)
    ]


def _composer_replacing(
    count: int, *, source_ref: dict[str, Any] | None = None
) -> tuple[FunctionModel, list[str]]:
    retries: list[str] = []

    def composer_fn(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        retries.extend(text for text in _retry_texts(messages) if text not in retries)
        if _tool_return_count(messages, "apply_canvas_patch") == 0 and not retries:
            brief = json.loads((_current_user_prompt(messages) or "{}").split("\n<learner_memory>", 1)[0])
            block: dict[str, Any] = {"type": "text", "content": "Rewritten.", "style": "default"}
            if source_ref is not None:
                block["source_refs"] = [source_ref]
            return ModelResponse(
                parts=[
                    ToolCallPart(
                        tool_name="apply_canvas_patch",
                        tool_call_id="patch",
                        args={
                            "operations": [
                                {
                                    "op": "replace",
                                    "block_id": focus["block_id"],
                                    "expected_revision": focus["revision"],
                                    "block": block,
                                }
                                for focus in brief["focus_blocks"][:count]
                            ]
                        },
                    )
                ]
            )
        return ModelResponse(
            parts=[ToolCallPart(tool_name=info.output_tools[0].name, tool_call_id="done", args=COMPLETION)]
        )

    return FunctionModel(composer_fn), retries


def test_revise_canvas_refuses_more_ids_than_one_composition_can_rewrite() -> None:
    with pytest.raises(ValidationError, match="revise_canvas"):
        ReviseCanvasArgs(
            block_ids=tuple(uuid4() for _ in range(9)),
            source_policy="grounded",
        )


def test_revise_canvas_requires_the_tutor_to_choose_a_source_policy() -> None:
    with pytest.raises(ValidationError):
        ReviseCanvasArgs.model_validate({"block_ids": [uuid4()]})


def test_revise_canvas_rejects_removed_model_authored_task_fields() -> None:
    with pytest.raises(ValidationError, match=r"requested_changes|established_context"):
        ReviseCanvasArgs.model_validate(
            {
                "block_ids": [uuid4()],
                "requested_changes": "Simplify this.",
                "established_context": ["Unverified context"],
                "fallback_task": "Simplify this.",
                "source_policy": "general_knowledge",
            }
        )


async def test_message_free_revision_without_fallback_task_does_not_inspect_or_mutate(
    db_session: AsyncSession, tmp_path
) -> None:
    factory = _factory(db_session)
    seed = await _seed(factory)
    captured: list[dict[str, Any]] = []
    returned: list[CanvasInspectionError] = []
    deps = _deps(
        seed,
        _services(factory, tmp_path),
        _composer_capture(captured),
        current_learner_request=None,
    )

    def tutor_fn(messages: list[ModelMessage], _info: AgentInfo) -> ModelResponse:
        if _tool_return_count(messages, "revise_canvas") == 0:
            return ModelResponse(
                parts=[
                    ToolCallPart(
                        tool_name="revise_canvas",
                        tool_call_id="missing-task",
                        args={
                            "revision": {
                                "block_ids": [str(seed.block_ids[0])],
                                "source_policy": "general_knowledge",
                            }
                        },
                    )
                ]
            )
        returned.extend(
            part.content
            for message in messages
            if isinstance(message, ModelRequest)
            for part in message.parts
            if isinstance(part, ToolReturnPart)
            and part.tool_name == "revise_canvas"
            and isinstance(part.content, CanvasInspectionError)
        )
        return ModelResponse(parts=[TextPart("I need a task for this interaction.")])

    await tutor_agent.run("", deps=deps, model=FunctionModel(tutor_fn))

    assert len(returned) == 1
    assert returned[0].code == "missing_revision_task"
    assert captured == []
    assert deps.canvas.revision_preview_ids == set()
    assert deps.canvas.committed == []
    async with factory() as session:
        block = await session.get(CanvasBlock, seed.block_ids[0])
    assert block is not None and block.revision == 1


@pytest.mark.parametrize("tool_name", ["revise_canvas", "inspect_canvas"])
async def test_foreign_canvas_id_returns_actionable_error_without_composing(
    tool_name: str, db_session: AsyncSession, tmp_path
) -> None:
    factory = _factory(db_session)
    seed = await _seed(factory)
    foreign = await _seed(factory)
    captured: list[dict[str, Any]] = []
    returned: list[CanvasInspectionError] = []

    def tutor_fn(messages: list[ModelMessage], _: AgentInfo) -> ModelResponse:
        if _tool_return_count(messages, tool_name) == 0:
            return ModelResponse(
                parts=[
                    ToolCallPart(
                        tool_name=tool_name,
                        tool_call_id="wrong-id",
                        args=(
                            {
                                "revision": {
                                    "block_ids": [str(foreign.block_ids[0])],
                                    "source_policy": "general_knowledge",
                                }
                            }
                            if tool_name == "revise_canvas"
                            else {"request": {"block_ids": [str(foreign.block_ids[0])]}}
                        ),
                    )
                ]
            )
        returned.extend(
            part.content
            for message in messages
            if isinstance(message, ModelRequest)
            for part in message.parts
            if isinstance(part, ToolReturnPart)
            and part.tool_name == tool_name
            and isinstance(part.content, CanvasInspectionError)
        )
        return ModelResponse(parts=[TextPart("I could not update it.")])

    await tutor_agent.run(
        "Clarify the drawing.",
        deps=_deps(seed, _services(factory, tmp_path), _composer_capture(captured)),
        model=FunctionModel(tutor_fn),
    )

    assert captured == []
    assert len(returned) == 1
    error = returned[0]
    assert error.code == "unknown_canvas_block"
    assert error.retryable is False
    assert error.detail == {"block_ids": [str(foreign.block_ids[0])]}
    assert error.message


async def test_rejected_revision_id_can_be_corrected_in_a_new_call(
    db_session: AsyncSession, tmp_path
) -> None:
    factory = _factory(db_session)
    seed = await _seed(factory)
    foreign = await _seed(factory)
    reports: list[dict[str, Any]] = []

    def tutor_fn(messages: list[ModelMessage], _: AgentInfo) -> ModelResponse:
        count = _tool_return_count(messages, "revise_canvas")
        if count < 3:
            block_id = foreign.block_ids[0] if count == 0 else seed.block_ids[0]
            return ModelResponse(
                parts=[
                    ToolCallPart(
                        tool_name="revise_canvas",
                        tool_call_id=f"revision-{count}",
                        args={
                            "revision": {
                                "block_ids": [str(block_id)],
                                "source_policy": "general_knowledge",
                            }
                        },
                    )
                ]
            )
        reports.append(_latest_report(messages))
        return ModelResponse(parts=[TextPart("The block was updated.")])

    await tutor_agent.run(
        "Clarify the drawing.",
        deps=_deps(seed, _services(factory, tmp_path), _composer_replacing(1)[0]),
        model=FunctionModel(tutor_fn),
    )

    assert reports[0]["status"] == "completed"
    assert reports[0]["block_ids"] == [str(seed.block_ids[0])]
    async with factory() as session:
        own = await session.get(CanvasBlock, seed.block_ids[0])
        other = await session.get(CanvasBlock, foreign.block_ids[0])
    assert own is not None and own.revision == 2
    assert other is not None and other.revision == 1


async def test_a_revision_asks_the_composer_to_rewrite_every_block_it_put_in_focus(
    db_session: AsyncSession, tmp_path
) -> None:
    factory = _factory(db_session)
    seed = await _seed(factory, block_count=6)
    services = _services(factory, tmp_path)

    captured: list[dict[str, Any]] = []
    await tutor_agent.run(
        "Simplify all six.",
        deps=_deps(seed, services, _composer_capture(captured)),
        model=_tutor_revising(*seed.block_ids),
    )

    assert captured
    assert captured[0]["block_count"] == {"minimum": 6, "maximum": 6}, (
        "six ids in must be six rewrites out; an envelope of three asks for a revision it then forbids"
    )


async def test_explicit_eight_block_replacement_still_reaches_composer(
    db_session: AsyncSession, tmp_path
) -> None:
    factory = _factory(db_session)
    seed = await _seed(factory, block_count=8)
    captured: list[dict[str, Any]] = []

    await tutor_agent.run(
        "Replace the whole example.",
        deps=_deps(seed, _services(factory, tmp_path), _composer_capture(captured)),
        model=_tutor_revising(*seed.block_ids),
    )

    assert len(captured[0]["focus_blocks"]) == 8
    assert captured[0]["block_count"] == {"minimum": 8, "maximum": 8}


async def test_a_half_finished_revision_is_never_reported_as_completed(
    db_session: AsyncSession, tmp_path
) -> None:
    factory = _factory(db_session)
    seed = await _seed(factory, block_count=4)
    services = _services(factory, tmp_path)
    focus = seed.block_ids[:3]
    reports: list[dict[str, Any]] = []

    def tutor_fn(messages: list[ModelMessage], _: AgentInfo) -> ModelResponse:
        count = _tool_return_count(messages, "revise_canvas")
        if count < 2:
            return ModelResponse(
                parts=[
                    ToolCallPart(
                        tool_name="revise_canvas",
                        tool_call_id=f"revise-{count}",
                        args={
                            "revision": {
                                "block_ids": [str(block_id) for block_id in focus],
                                "source_policy": "grounded",
                            }
                        },
                    )
                ]
            )
        reports.append(_latest_report(messages))
        return ModelResponse(parts=[TextPart("Rewritten.")])

    await tutor_agent.run(
        "Simplify the first three.",
        deps=_deps(seed, services, _composer_replacing(1)[0]),
        model=FunctionModel(tutor_fn),
    )

    assert reports
    assert reports[0]["status"] == "partial", "one rewrite out of three is not a completed revision"
    named = json.dumps(reports[0]["failures"])
    assert all(str(block_id) in named for block_id in focus[1:]), (
        "the report must name the blocks the revision never touched"
    )
    incomplete = next(
        failure["message"] for failure in reports[0]["failures"] if failure["code"] == "incomplete_revision"
    )
    assert "revise_canvas" in incomplete, (
        f"the tool that finishes a half-finished revision has to be nameable in it: {incomplete}"
    )
    assert "learner" in incomplete, (
        f"the other move is telling the learner which parts still read the old way: {incomplete}"
    )


async def test_a_rejected_patch_tells_the_model_which_source_ref_failed(
    db_session: AsyncSession, tmp_path
) -> None:
    factory = _factory(db_session)
    seed = await _seed(factory)
    services = _services(factory, tmp_path)
    stranger = uuid4()
    composer, retries = _composer_replacing(1, source_ref={"source_id": str(stranger), "page_number": 7})

    await tutor_agent.run(
        "Simplify the first block.",
        deps=_deps(seed, services, composer),
        model=_tutor_revising(seed.block_ids[0]),
    )

    assert retries, "an unresolvable source reference must come back as a retryable model mistake"
    assert str(stranger) in retries[0] and "7" in retries[0], (
        f"the retry must name the offending reference, not only the rule it broke: {retries[0]}"
    )


async def test_compose_canvas_cannot_be_handed_a_revise_brief(db_session: AsyncSession, tmp_path) -> None:
    factory = _factory(db_session)
    seed = await _seed(factory)
    services = _services(factory, tmp_path)
    captured: list[dict[str, Any]] = []

    result = await tutor_agent.run(
        "Rewrite the opening.",
        deps=_deps(seed, services, _composer_capture(captured)),
        model=_tutor_composing(
            {
                "schema_version": 1,
                "mode": "revise",
                "objective": "Rewrite the opening block.",
                "depth": "standard",
                "audience": {"level": "mixed", "language": "en"},
                "constraints": [],
                "style_contract": [],
                "block_count": {"minimum": 1, "maximum": 1},
                "plan_item": None,
                "focus_blocks": [
                    {
                        "block_id": str(seed.block_ids[0]),
                        "type": "text",
                        "revision": 1,
                        "semantic_label": "Block 0",
                        "payload": {"content": "Original block 0."},
                        "source_refs": [],
                    }
                ],
                "source_policy": "general_knowledge",
                "grounding": [],
            }
        ),
    )

    assert not captured, "a revise brief must never reach the Composer through the append-only tool"
    retries = _retry_texts(result.all_messages())
    assert retries and "mode" in retries[0], f"the refusal must name the field that is wrong: {retries}"


async def test_a_revision_is_never_told_to_open_the_canvas_with_a_heading(
    db_session: AsyncSession, tmp_path
) -> None:
    factory = _factory(db_session)
    seed = await _seed(factory)
    services = _services(factory, tmp_path)

    captured: list[dict[str, Any]] = []
    await tutor_agent.run(
        "Simplify the first block.",
        deps=_deps(seed, services, _composer_capture(captured)),
        model=_tutor_revising(seed.block_ids[0]),
    )

    assert captured
    assert OPENING_HEADING_CONSTRAINT not in captured[0]["constraints"], (
        "a revise brief must not order the one operation its placement gate rejects"
    )


async def test_a_revision_cannot_queue_an_illustration(db_session: AsyncSession, tmp_path) -> None:
    factory = _factory(db_session)
    seed = await _seed(factory)
    services = _services(factory, tmp_path)
    retries: list[str] = []

    def composer_fn(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        retries.extend(text for text in _retry_texts(messages) if text not in retries)
        if _tool_return_count(messages, "queue_illustration") == 0 and not retries:
            return ModelResponse(
                parts=[
                    ToolCallPart(
                        tool_name="queue_illustration",
                        tool_call_id="illustration",
                        args={
                            "request": {
                                "schema_version": 1,
                                "title": "The core intuition",
                                "alt_text": "An intuition diagram of the core idea.",
                                "description": "A visual metaphor for the mechanism.",
                                "intuition": "A ball rolling downhill.",
                                "audience": {"level": "beginner", "language": "en"},
                                "constraints": [],
                            },
                            "fallback": {
                                "type": "text",
                                "content": "The mechanism settles like a ball into its lowest point.",
                                "style": "default",
                            },
                        },
                    )
                ]
            )
        return ModelResponse(
            parts=[ToolCallPart(tool_name=info.output_tools[0].name, tool_call_id="done", args=COMPLETION)]
        )

    await tutor_agent.run(
        "Add an intuition drawing to the first block.",
        deps=_deps(seed, services, FunctionModel(composer_fn)),
        model=_tutor_revising(seed.block_ids[0]),
    )

    async with factory() as session:
        types = list(
            await session.scalars(
                select(CanvasBlock.type)
                .where(CanvasBlock.study_id == seed.study_id)
                .order_by(CanvasBlock.position)
            )
        )
    assert "illustration" not in types, f"a revise queued a placeholder the canvas cannot delete: {types}"
    assert types == ["text"] * len(seed.block_ids), f"the canvas must still be the original blocks: {types}"
    assert retries, "the placement gate must refuse the queue, not silently skip it"
    assert "requested focus" in retries[0], f"the revision must reject an untargeted queue: {retries}"


async def test_a_drawing_revision_returns_a_pending_receipt_without_appending(
    db_session: AsyncSession, tmp_path
) -> None:
    factory = _factory(db_session)
    seed = await _seed(factory)
    async with factory() as session, session.begin():
        block = await session.get(CanvasBlock, seed.block_ids[0])
        assert block is not None
        block.type = "illustration"
        block.semantic_label = "Original drawing"
        block.payload = {
            "title": "Original drawing",
            "alt_text": "Original drawing",
            "description": "Original drawing",
            "svg": (
                '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10" role="img">'
                "<title>Old</title><desc>Old</desc>"
                '<circle class="ill-fill-a" cx="5" cy="5" r="2"/></svg>'
            ),
        }
    services = _services(factory, tmp_path)
    reports: list[dict[str, Any]] = []

    def composer_fn(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        if _tool_return_count(messages, "queue_illustration") == 0:
            return ModelResponse(
                parts=[
                    ToolCallPart(
                        tool_name="queue_illustration",
                        tool_call_id="drawing-revision",
                        args={
                            "request": {
                                "schema_version": 1,
                                "title": "Revised drawing",
                                "alt_text": "Revised drawing",
                                "description": "Revise the drawing",
                                "intuition": "Add a label to the circle.",
                                "audience": {"level": "mixed", "language": "English"},
                                "constraints": [],
                            },
                            "block_id": str(seed.block_ids[0]),
                            "expected_revision": 1,
                            "fallback": {
                                "type": "text",
                                "content": "The circle represents the original idea.",
                            },
                        },
                    )
                ]
            )
        return ModelResponse(
            parts=[ToolCallPart(tool_name=info.output_tools[0].name, tool_call_id="done", args=COMPLETION)]
        )

    def tutor_fn(messages: list[ModelMessage], _: AgentInfo) -> ModelResponse:
        count = _tool_return_count(messages, "revise_canvas")
        if count < 2:
            return ModelResponse(
                parts=[
                    ToolCallPart(
                        tool_name="revise_canvas",
                        tool_call_id=f"revise-{count}",
                        args={
                            "revision": {
                                "block_ids": [str(seed.block_ids[0])],
                                "source_policy": "general_knowledge",
                            }
                        },
                    )
                ]
            )
        reports.append(_latest_report(messages))
        return ModelResponse(parts=[TextPart("The drawing is updating.")])

    await tutor_agent.run(
        "Add a label to the drawing.",
        deps=_deps(seed, services, FunctionModel(composer_fn)),
        model=FunctionModel(tutor_fn),
    )

    assert reports and reports[0]["status"] == "completed"
    assert reports[0]["pending_illustration_ids"] == [str(seed.block_ids[0])]
    assert reports[0]["pending_illustration_view"] == "previous_drawing"
    async with factory() as session:
        blocks = (
            await session.scalars(
                select(CanvasBlock)
                .where(CanvasBlock.study_id == seed.study_id)
                .order_by(CanvasBlock.position)
            )
        ).all()
        assert len(blocks) == len(seed.block_ids)
        assert blocks[0].id == seed.block_ids[0]
        assert blocks[0].status == "pending" and blocks[0].payload["svg"]


async def test_a_new_composition_carries_the_audience_frame_the_composer_is_told_to_honor(
    db_session: AsyncSession, tmp_path
) -> None:
    factory = _factory(db_session)
    seed = await _seed(factory)
    services = _services(factory, tmp_path)
    memory = (
        MemoryProjection(
            id=uuid4(),
            concept_key="explanation_style",
            kind="preference",
            observation="Prefers a concrete example before notation.",
            basis="stated",
            status="active",
        ),
    )

    captured: list[dict[str, Any]] = []
    prompts: list[str] = []
    await tutor_agent.run(
        "Me ensine fotossíntese.",
        deps=_deps(
            seed,
            services,
            _composer_capture(captured, prompts),
            language="Brazilian Portuguese (pt-BR)",
            user_memory=memory,
        ),
        model=_tutor_composing(_grounded_brief("general_knowledge")),
    )

    assert captured
    audience = captured[0]["audience"]
    assert audience["language"] == "Brazilian Portuguese (pt-BR)"
    assert audience["level"] == "mixed"
    assert (
        "<global>\n- preference (stated): Prefers a concrete example before notation.\n</global>"
        in prompts[0]
    )
    assert "concept_key" not in prompts[0]


async def test_a_language_note_recorded_this_turn_reaches_the_composer(
    db_session: AsyncSession, tmp_path
) -> None:
    factory = _factory(db_session)
    seed = await _seed(factory)
    services = _services(factory, tmp_path)

    captured: list[dict[str, Any]] = []
    prompts: list[str] = []
    await tutor_agent.run(
        "Me ensine fotossíntese.",
        deps=_deps(
            seed,
            services,
            _composer_capture(captured, prompts),
            language=UNDETERMINED_LANGUAGE,
        ),
        model=_tutor_recording_language_then_composing(
            _grounded_brief("general_knowledge"),
            observation="Brazilian Portuguese (pt-BR)",
        ),
    )

    assert captured
    assert captured[0]["audience"]["language"] == "Brazilian Portuguese (pt-BR)", (
        "a language recorded this turn must reach the Composer for this composition, not the "
        f"frozen snapshot or the brief's English fill: got {captured[0]['audience']['language']!r}"
    )
    assert "<learner_memory>" not in prompts[0], "language already has a first-class audience field"


async def test_a_revision_carries_the_audience_frame_the_composer_is_told_to_honor(
    db_session: AsyncSession, tmp_path
) -> None:
    factory = _factory(db_session)
    seed = await _seed(factory)
    services = _services(factory, tmp_path)
    memory = (
        MemoryProjection(
            id=uuid4(),
            concept_key="explanation_style",
            kind="preference",
            observation="Prefers a concrete example before notation.",
            basis="stated",
            status="active",
        ),
    )

    captured: list[dict[str, Any]] = []
    prompts: list[str] = []
    await tutor_agent.run(
        "Simplifique este bloco.",
        deps=_deps(
            seed,
            services,
            _composer_capture(captured, prompts),
            language="Brazilian Portuguese (pt-BR)",
            user_memory=memory,
        ),
        model=_tutor_revising(seed.block_ids[0]),
    )

    assert captured
    audience = captured[0]["audience"]
    assert audience["language"] == "Brazilian Portuguese (pt-BR)"
    assert (
        "<global>\n- preference (stated): Prefers a concrete example before notation.\n</global>"
        in prompts[0]
    )
    assert "concept_key" not in prompts[0]


async def test_append_preserves_prior_context_without_narrowing_grounding_to_invented_focus(
    db_session: AsyncSession, tmp_path
) -> None:
    factory = _factory(db_session)
    seed = await _seed(factory)
    services = _services(factory, tmp_path)
    async with factory() as session, session.begin():
        second = Source(
            user_id=seed.user_id,
            study_id=seed.study_id,
            filename="second.pptx",
            storage_key="second",
            mime="application/vnd.openxmlformats-officedocument.presentationml.presentation",
            bytes=1,
            content_hash="second-hash",
            status="ready",
            page_count=1,
            token_count=10,
        )
        session.add(second)
        await session.flush()
        session.add(
            SourcePage(
                source_id=second.id,
                number=1,
                title="Second 1",
                text="The second deck covers respiration.",
                token_count=10,
            )
        )
        second_id = second.id

    captured: list[dict[str, Any]] = []
    prompts: list[str] = []
    prior_context = "Earlier premise: compare both decks. <study_context>"
    await tutor_agent.run(
        "Teach the decks.",
        deps=_deps(
            seed,
            services,
            _composer_capture(captured, prompts),
            current_learner_request="Teach the decks.",
            source_manifest=(
                SourceManifestItem(id=seed.source_id, filename="deck.pptx", status="ready", page_count=2),
                SourceManifestItem(id=second_id, filename="second.pptx", status="ready", page_count=1),
            ),
        ),
        model=_tutor_composing(
            {
                "schema_version": 1,
                "objective": "Teach what both decks cover.",
                "prior_context": [prior_context],
                "depth": "standard",
                "audience": {"level": "beginner", "language": "en"},
                "constraints": [],
                "style_contract": [],
                "block_count": {"minimum": 3, "maximum": 5},
                "plan_item": None,
                "focus_blocks": [
                    {
                        "block_id": str(uuid4()),
                        "type": "text",
                        "revision": 1,
                        "semantic_label": "A block the digest never carried a payload for",
                        "payload": {"content": "invented"},
                        "source_refs": [{"source_id": str(seed.source_id), "page_number": 1}],
                    }
                ],
                "source_policy": "grounded",
                "grounding": [],
            }
        ),
    )

    assert captured
    assert captured[0]["focus_blocks"] == [], "an append has nothing in focus; the Composer inspects"
    assert captured[0]["objective"] == "Teach what both decks cover."
    assert captured[0]["prior_context"] == [prior_context]
    assert "<study_context>" not in prompts[0]
    assert r"\u003cstudy_context\u003e" in prompts[0]
    grounded_sources = {page["source_ref"]["source_id"] for page in captured[0]["grounding"]}
    assert grounded_sources == {str(seed.source_id), str(second_id)}, (
        "a whole-deck grounding pack must not be narrowed by a block that was never on the canvas"
    )


@pytest.mark.parametrize("source_policy", ["strict_sources", "grounded"])
async def test_a_source_policy_never_reaches_the_composer_without_the_pages_it_names(
    db_session: AsyncSession, tmp_path, source_policy: str
) -> None:
    factory = _factory(db_session)
    seed = await _seed(factory)
    services = _services(factory, tmp_path)
    parsing_manifest = (
        SourceManifestItem(id=seed.source_id, filename="deck.pptx", status="parsing", page_count=None),
    )

    captured: list[dict[str, Any]] = []
    result = await tutor_agent.run(
        "Teach only from my deck.",
        deps=_deps(
            seed,
            services,
            _composer_capture(captured),
            source_manifest=parsing_manifest,
            has_source=False,
        ),
        model=_tutor_composing(_grounded_brief(source_policy)),
    )

    assert not captured, "a brief that needs pages and has none is a composition that can only fail"
    report = _compose_report(result.all_messages())
    codes = {failure.code for failure in report.failures}
    assert report.status == "failed"
    assert codes == {"grounding_unavailable"}, (
        f"the Tutor owns the conversation and must be told why nothing was authored: {report}"
    )
    assert "general_knowledge" in report.failures[0].message


async def test_a_ready_deck_of_blank_pages_cannot_silently_ground(db_session: AsyncSession, tmp_path) -> None:
    factory = _factory(db_session)
    seed = await _seed(factory)
    async with factory() as session, session.begin():
        pages = (
            await session.scalars(select(SourcePage).where(SourcePage.source_id == seed.source_id))
        ).all()
        for page in pages:
            page.text = "  \n"
        page_count = len(pages)
    assert page_count == 2

    services = _services(factory, tmp_path)
    pack = await services.sources.grounding_pack(study_id=seed.study_id)
    assert pack.pages == ()
    assert pack.omitted_pages == page_count, (
        "blank slides that never entered the pack must not look like a fully grounded deck"
    )
    assert pack.omitted == ((seed.source_id, 1), (seed.source_id, 2))

    captured: list[dict[str, Any]] = []
    result = await tutor_agent.run(
        "Teach me from my deck.",
        deps=_deps(seed, services, _composer_capture(captured)),
        model=_tutor_composing(_grounded_brief("grounded")),
    )

    assert not captured, "an empty pack must not reach the Composer as general_knowledge"
    report = _compose_report(result.all_messages())
    assert report.status == "failed"
    assert {failure.code for failure in report.failures} == {"grounding_unavailable"}
    assert "general_knowledge" in report.failures[0].message


def _grounded_brief(source_policy: str) -> dict[str, Any]:
    return {
        "schema_version": 1,
        "objective": "Teach what the deck covers.",
        "depth": "standard",
        "audience": {"level": "beginner", "language": "en"},
        "constraints": [],
        "style_contract": [],
        "block_count": {"minimum": 3, "maximum": 5},
        "plan_item": None,
        "focus_blocks": [],
        "source_policy": source_policy,
        "grounding": [],
    }


def _compose_report(messages: list[ModelMessage]) -> CompositionReport:
    for message in reversed(messages):
        if not isinstance(message, ModelRequest):
            continue
        for part in reversed(message.parts):
            if isinstance(part, ToolReturnPart) and part.tool_name == "compose_canvas":
                assert isinstance(part.content, CompositionReport)
                return part.content
    raise AssertionError("compose_canvas never returned")


def _latest_report(messages: list[ModelMessage]) -> dict[str, Any]:
    for message in reversed(messages):
        if not isinstance(message, ModelRequest):
            continue
        for part in reversed(message.parts):
            if isinstance(part, ToolReturnPart) and part.tool_name == "revise_canvas":
                assert isinstance(part.content, CompositionReport)
                return part.content.model_dump(mode="json")
    raise AssertionError("revise_canvas never returned")


def _latest_revision_preview(messages: list[ModelMessage]) -> CanvasRevisionPreview:
    for message in reversed(messages):
        if not isinstance(message, ModelRequest):
            continue
        for part in reversed(message.parts):
            if isinstance(part, ToolReturnPart) and isinstance(part.content, CanvasRevisionPreview):
                return part.content
    raise AssertionError("revise_canvas never returned a preview")


async def test_a_revision_wider_than_one_patch_gets_a_sentence_it_can_act_on(
    db_session: AsyncSession, tmp_path
) -> None:
    factory = _factory(db_session)
    seed = await _seed(factory, block_count=6)
    services = _services(factory, tmp_path)
    focus = seed.block_ids[:6]
    composer, retries = _composer_replacing(6)

    def tutor_fn(messages: list[ModelMessage], _: AgentInfo) -> ModelResponse:
        count = _tool_return_count(messages, "revise_canvas")
        if count < 2:
            return ModelResponse(
                parts=[
                    ToolCallPart(
                        tool_name="revise_canvas",
                        tool_call_id=f"revise-{count}",
                        args={
                            "revision": {
                                "block_ids": [str(block_id) for block_id in focus],
                                "source_policy": "grounded",
                            }
                        },
                    )
                ]
            )
        return ModelResponse(parts=[TextPart("Rewritten.")])

    await tutor_agent.run(
        "Simplify all six.",
        deps=_deps(seed, services, composer),
        model=FunctionModel(tutor_fn),
    )

    assert retries, "an oversized patch must come back to the model"
    retry = retries[0]
    assert "three" in retry and "repeat the call" in retry, (
        f"the retry must name the cap and the way around it: {retry}"
    )
    assert "ComposerReplaceOperation" not in retry and len(retry) < 300, (
        f"a raw pydantic dump is not a corrective message ({len(retry)} chars): {retry[:160]}"
    )


async def test_a_composition_that_commits_nothing_hands_the_tutor_a_move_and_not_just_a_fact(
    db_session: AsyncSession, tmp_path
) -> None:
    factory = _factory(db_session)
    seed = await _seed(factory)
    services = _services(factory, tmp_path)

    captured: list[dict[str, Any]] = []
    result = await tutor_agent.run(
        "Teach me photosynthesis.",
        deps=_deps(seed, services, _composer_capture(captured)),
        model=_tutor_composing(_grounded_brief("general_knowledge")),
    )

    report = next(
        part.content
        for message in result.all_messages()
        if isinstance(message, ModelRequest)
        for part in message.parts
        if isinstance(part, ToolReturnPart) and part.tool_name == "compose_canvas"
    )
    assert isinstance(report, CompositionReport)
    assert report.status == "failed" and report.block_ids == ()
    message = next(failure.message for failure in report.failures if failure.code == "no_committed_patches")
    assert "hand off" in message.casefold(), (
        f"the move this failure forbids is the one <success> licenses: {message}"
    )
    assert "brief" in message and "chat" in message, (
        f"a failure with no alternative move leaves the Tutor its own invention: {message}"
    )


def _composer_recovering_from_an_oversized_patch(
    reports: list[dict[str, Any]],
) -> FunctionModel:

    def composer_fn(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        committed = _tool_return_count(messages, "apply_canvas_patch")
        focus = json.loads((_current_user_prompt(messages) or "{}").split("\n<learner_memory>", 1)[0])[
            "focus_blocks"
        ]
        retried = bool(_retry_texts(messages))

        def patch(window: list[dict[str, Any]], call_id: str) -> ModelResponse:
            return ModelResponse(
                parts=[
                    ToolCallPart(
                        tool_name="apply_canvas_patch",
                        tool_call_id=call_id,
                        args={
                            "operations": [
                                {
                                    "op": "replace",
                                    "block_id": block["block_id"],
                                    "expected_revision": block["revision"],
                                    "block": {
                                        "type": "text",
                                        "content": "Rewritten.",
                                        "style": "default",
                                    },
                                }
                                for block in window
                            ]
                        },
                    )
                ]
            )

        if not retried:
            return patch(focus, "too-wide")
        if committed == 0:
            return patch(focus[:3], "first-half")
        if committed == 1:
            return patch(focus[3:6], "second-half")
        return ModelResponse(
            parts=[ToolCallPart(tool_name=info.output_tools[0].name, tool_call_id="done", args=COMPLETION)]
        )

    return FunctionModel(composer_fn)


async def test_a_recovered_retry_does_not_report_a_finished_revision_as_partial(
    db_session: AsyncSession, tmp_path
) -> None:
    factory = _factory(db_session)
    seed = await _seed(factory, block_count=6)
    services = _services(factory, tmp_path)
    focus = seed.block_ids[:6]
    reports: list[dict[str, Any]] = []

    def tutor_fn(messages: list[ModelMessage], _: AgentInfo) -> ModelResponse:
        count = _tool_return_count(messages, "revise_canvas")
        if count < 2:
            return ModelResponse(
                parts=[
                    ToolCallPart(
                        tool_name="revise_canvas",
                        tool_call_id=f"revise-{count}",
                        args={
                            "revision": {
                                "block_ids": [str(block_id) for block_id in focus],
                                "source_policy": "grounded",
                            }
                        },
                    )
                ]
            )
        reports.append(_latest_report(messages))
        return ModelResponse(parts=[TextPart("Rewritten.")])

    await tutor_agent.run(
        "Simplify all six.",
        deps=_deps(seed, services, _composer_recovering_from_an_oversized_patch(reports)),
        model=FunctionModel(tutor_fn),
    )

    assert reports
    report = reports[0]
    assert len(report["block_ids"]) == 6, "every focus block was rewritten across the two patches"
    assert report["status"] == "completed", (
        f"a recovered retry is not a partial composition: {report['status']} / {report['failures']}"
    )


async def test_wrong_revision_id_retry_names_offender_and_exact_focus_then_recovers(
    db_session: AsyncSession, tmp_path
) -> None:
    factory = _factory(db_session)
    seed = await _seed(factory, block_count=4)
    focus_ids = seed.block_ids[:3]
    wrong_id = UUID(int=focus_ids[1].int ^ 1)
    assert wrong_id not in seed.block_ids
    retries: list[str] = []

    def composer_fn(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        brief = json.loads((_current_user_prompt(messages) or "{}").split("\n<learner_memory>", 1)[0])
        focus = brief["focus_blocks"]
        committed = _tool_return_count(messages, "apply_canvas_patch")
        retry_texts = _retry_texts(messages)

        def patch(targets: list[tuple[str, int]], call_id: str) -> ModelResponse:
            return ModelResponse(
                parts=[
                    ToolCallPart(
                        tool_name="apply_canvas_patch",
                        tool_call_id=call_id,
                        args={
                            "operations": [
                                {
                                    "op": "replace",
                                    "block_id": block_id,
                                    "expected_revision": revision,
                                    "block": {"type": "text", "content": "Revised.", "style": "default"},
                                }
                                for block_id, revision in targets
                            ]
                        },
                    )
                ]
            )

        if committed == 0:
            return patch([(focus[0]["block_id"], focus[0]["revision"])], "valid-a")
        if committed == 1 and not retry_texts:
            return patch([(str(wrong_id), focus[1]["revision"])], "wrong-b")
        if committed == 1:
            retries.extend(retry_texts)
            return patch(
                [(block["block_id"], block["revision"]) for block in focus[1:]],
                "correct-b-c",
            )
        return ModelResponse(
            parts=[ToolCallPart(tool_name=info.output_tools[0].name, tool_call_id="done", args=COMPLETION)]
        )

    result = await tutor_agent.run(
        "Revise these three blocks.",
        deps=_deps(seed, _services(factory, tmp_path), FunctionModel(composer_fn)),
        model=_tutor_revising(*focus_ids, source_policy="general_knowledge"),
    )

    assert len(retries) == 1
    assert str(wrong_id) in retries[0]
    assert all(str(block_id) in retries[0] for block_id in focus_ids)
    assert _latest_report(result.all_messages())["status"] == "completed"
    async with factory() as session:
        blocks = [await session.get(CanvasBlock, block_id) for block_id in seed.block_ids]
    assert [block.revision for block in blocks if block is not None] == [2, 2, 2, 1]


async def test_repeated_wrong_revision_id_exhausts_retries_after_valid_commit(
    db_session: AsyncSession, tmp_path
) -> None:
    factory = _factory(db_session)
    seed = await _seed(factory, block_count=4)
    focus_ids = seed.block_ids[:3]
    wrong_id = UUID(int=focus_ids[1].int ^ 1)
    attempts = 0

    def composer_fn(messages: list[ModelMessage], _info: AgentInfo) -> ModelResponse:
        nonlocal attempts
        brief = json.loads((_current_user_prompt(messages) or "{}").split("\n<learner_memory>", 1)[0])
        focus = brief["focus_blocks"]
        committed = _tool_return_count(messages, "apply_canvas_patch")
        attempts += 1
        target = focus[0]["block_id"] if committed == 0 else str(wrong_id)
        revision = focus[0]["revision"] if committed == 0 else focus[1]["revision"]
        return ModelResponse(
            parts=[
                ToolCallPart(
                    tool_name="apply_canvas_patch",
                    tool_call_id=f"attempt-{attempts}",
                    args={
                        "operations": [
                            {
                                "op": "replace",
                                "block_id": target,
                                "expected_revision": revision,
                                "block": {"type": "text", "content": "Revised.", "style": "default"},
                            }
                        ]
                    },
                )
            ]
        )

    with pytest.raises(UnexpectedModelBehavior, match="max retries count of 2"):
        await tutor_agent.run(
            "Revise these three blocks.",
            deps=_deps(seed, _services(factory, tmp_path), FunctionModel(composer_fn)),
            model=_tutor_revising(*focus_ids, source_policy="general_knowledge"),
        )

    assert attempts == 4
    async with factory() as session:
        blocks = [await session.get(CanvasBlock, block_id) for block_id in seed.block_ids]
    assert [block.revision for block in blocks if block is not None] == [2, 1, 1, 1]


async def test_revision_rejects_append_type_before_committing_mixed_patch(
    db_session: AsyncSession, tmp_path
) -> None:
    factory = _factory(db_session)
    seed = await _seed(factory, block_count=4)
    focus_ids = seed.block_ids[:3]
    retries: list[str] = []

    def composer_fn(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        brief = json.loads((_current_user_prompt(messages) or "{}").split("\n<learner_memory>", 1)[0])
        focus = brief["focus_blocks"]
        committed = _tool_return_count(messages, "apply_canvas_patch")
        retry_texts = _retry_texts(messages)
        if retry_texts:
            retries.extend(retry_texts)
            return ModelResponse(
                parts=[
                    ToolCallPart(tool_name=info.output_tools[0].name, tool_call_id="done", args=COMPLETION)
                ]
            )
        operations: list[dict[str, Any]] = [
            {
                "op": "replace",
                "block_id": focus[committed]["block_id"],
                "expected_revision": focus[committed]["revision"],
                "block": {"type": "text", "content": "Revised.", "style": "default"},
            }
        ]
        if committed:
            operations.append(
                {
                    "op": "append",
                    "blocks": [{"type": "text", "content": "Not permitted.", "style": "default"}],
                }
            )
        return ModelResponse(
            parts=[
                ToolCallPart(
                    tool_name="apply_canvas_patch",
                    tool_call_id=f"patch-{committed}",
                    args={"operations": operations},
                )
            ]
        )

    await tutor_agent.run(
        "Revise these three blocks.",
        deps=_deps(seed, _services(factory, tmp_path), FunctionModel(composer_fn)),
        model=_tutor_revising(*focus_ids, source_policy="general_knowledge"),
    )

    assert len(retries) == 1
    assert "append" in retries[0]
    async with factory() as session:
        blocks = [await session.get(CanvasBlock, block_id) for block_id in seed.block_ids]
    assert [block.revision for block in blocks if block is not None] == [2, 1, 1, 1]


async def test_append_recovers_from_two_distinct_rejections_without_invalid_commits(
    db_session: AsyncSession, tmp_path
) -> None:
    factory = _factory(db_session)
    seed = await _seed(factory)
    retries: list[str] = []
    blocks = [{"type": "text", "content": f"Step {number}.", "style": "default"} for number in range(4)]
    quiz = {
        "type": "quiz",
        "question": "Which step comes first?",
        "quiz_type": "multiple_choice",
        "options": ["Step 1", "Step 4"],
        "correct_answer": "Step 1",
    }

    def composer_fn(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        retries[:] = _retry_texts(messages)
        committed = _tool_return_count(messages, "apply_canvas_patch")
        if len(retries) < 2:
            proposed_quiz = {**quiz, "quiz_type": "open", "options": None} if not retries else quiz
            operations = [
                {"op": "append", "blocks": blocks[:3]},
                {"op": "append", "blocks": [blocks[3], proposed_quiz]},
            ]
        elif committed == 0:
            operations = [{"op": "append", "blocks": blocks[:3]}]
        elif committed == 1:
            operations = [{"op": "append", "blocks": [blocks[3], quiz]}]
        else:
            return ModelResponse(
                parts=[
                    ToolCallPart(tool_name=info.output_tools[0].name, tool_call_id="done", args=COMPLETION)
                ]
            )
        return ModelResponse(
            parts=[
                ToolCallPart(
                    tool_name="apply_canvas_patch",
                    tool_call_id=f"patch-{len(retries)}-{committed}",
                    args={"operations": operations},
                )
            ]
        )

    deps = _deps(seed, _services(factory, tmp_path), FunctionModel(composer_fn))
    await tutor_agent.run(
        "Explain a procedure and let me practice.",
        deps=deps,
        model=_tutor_composing(
            {
                "schema_version": 1,
                "objective": "Explain a procedure and add practice.",
                "depth": "standard",
                "audience": {"level": "mixed", "language": "en"},
                "constraints": [],
                "style_contract": [],
                "block_count": {"minimum": 3, "maximum": 5},
                "plan_item": None,
                "focus_blocks": [],
                "source_policy": "general_knowledge",
            }
        ),
    )

    assert len(retries) == 2
    assert "open quizzes" in retries[0]
    assert "at most three blocks" in retries[1]
    assert [len(patch.result.blocks) for patch in deps.canvas.committed] == [3, 2]
    async with factory() as session:
        persisted = (
            await session.scalars(
                select(CanvasBlock)
                .where(CanvasBlock.study_id == seed.study_id)
                .order_by(CanvasBlock.position)
            )
        ).all()
    assert len(persisted) == len(seed.block_ids) + 5


async def test_append_retry_allowance_still_terminates(db_session: AsyncSession, tmp_path) -> None:
    factory = _factory(db_session)
    seed = await _seed(factory)
    attempts = 0

    def composer_fn(_messages: list[ModelMessage], _info: AgentInfo) -> ModelResponse:
        nonlocal attempts
        attempts += 1
        return ModelResponse(
            parts=[
                ToolCallPart(
                    tool_name="apply_canvas_patch",
                    tool_call_id=f"invalid-{attempts}",
                    args={
                        "operations": [
                            {
                                "op": "append",
                                "blocks": [
                                    {
                                        "type": "quiz",
                                        "question": "Explain your answer.",
                                        "quiz_type": "open",
                                        "correct_answer": "An answer that must not be stored.",
                                    }
                                ],
                            }
                        ]
                    },
                )
            ]
        )

    deps = _deps(seed, _services(factory, tmp_path), FunctionModel(composer_fn))
    with pytest.raises(UnexpectedModelBehavior, match="max retries count of 2"):
        await tutor_agent.run(
            "Teach this with practice.",
            deps=deps,
            model=_tutor_composing(
                {
                    "schema_version": 1,
                    "objective": "Teach one concept and practice it.",
                    "depth": "standard",
                    "audience": {"level": "mixed", "language": "en"},
                    "constraints": [],
                    "style_contract": [],
                    "block_count": {"minimum": 3, "maximum": 3},
                    "plan_item": None,
                    "focus_blocks": [],
                    "source_policy": "general_knowledge",
                }
            ),
        )
    assert attempts == 3
    assert not deps.canvas.committed


_SWAP_SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 120 60" role="img">'
    "<title>Intuition</title><desc>A ball settling into a valley.</desc>"
    '<circle class="ill-fill-a ill-stroke-a" cx="60" cy="40" r="8"/>'
    '<text class="ill-text" x="20" y="55">Minimum</text></svg>'
)


async def _swap_an_illustration(
    factory: async_sessionmaker[AsyncSession],
    *,
    study_id: UUID,
    run_id: UUID,
    expected_canvas_version: int,
) -> None:
    bus = InMemoryStudyEventBus()
    async with factory() as session:
        queued = await queue_illustration(
            command_id=uuid4(),
            study_id=study_id,
            run_id=run_id,
            expected_canvas_version=expected_canvas_version,
            placeholder=IllustrationBlock(title="Intuition", alt_text="alt", description="desc"),
            fallback_source_refs=(),
            request={
                "request": {
                    "schema_version": 1,
                    "title": "The core intuition",
                    "alt_text": "An intuition diagram.",
                    "description": "A visual metaphor.",
                    "intuition": "a ball rolling downhill",
                    "audience": {"level": "beginner", "language": "English"},
                    "constraints": [],
                },
                "fallback": {
                    "type": "text",
                    "content": "The mechanism settles like a ball into its lowest point.",
                    "style": "default",
                    "source_refs": [],
                },
            },
            session=session,
            wake_channel=bus,
        )

    def illustrator(_messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        return ModelResponse(
            parts=[
                ToolCallPart(
                    tool_name=info.output_tools[0].name,
                    tool_call_id="svg",
                    args={"schema_version": 1, "svg": _SWAP_SVG},
                )
            ]
        )

    service = IllustrationJobService(
        session_factory=factory,
        wake_channel=bus,
        executor=PydanticIllustrationExecutor(
            binding=ModelBinding(model=FunctionModel(illustrator), settings={"thinking": "high"}),
        ),
    )
    await service.run_job(queued.job_id, RunControl())


async def test_an_illustration_swap_does_not_trap_a_follow_up_revision_on_a_stale_canvas_version(
    db_session: AsyncSession, tmp_path
) -> None:
    factory = _factory(db_session)
    seed = await _seed(factory, block_count=2)
    services = _services(factory, tmp_path)
    await _swap_an_illustration(
        factory,
        study_id=seed.study_id,
        run_id=seed.run_id,
        expected_canvas_version=len(seed.block_ids),
    )
    async with factory() as session:
        study = await session.get(Study, seed.study_id)
        assert study is not None
        live_version = study.canvas_version
    assert live_version == len(seed.block_ids) + 2, "queue then swap must each bump canvas_version"

    retries: list[str] = []
    reports: list[dict[str, Any]] = []
    focus_id = seed.block_ids[0]

    def composer_fn(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        retries.extend(text for text in _retry_texts(messages) if text not in retries)
        if _tool_return_count(messages, "apply_canvas_patch") == 0:
            brief = json.loads((_current_user_prompt(messages) or "{}").split("\n<learner_memory>", 1)[0])
            focus = brief["focus_blocks"][0]
            return ModelResponse(
                parts=[
                    ToolCallPart(
                        tool_name="apply_canvas_patch",
                        tool_call_id="patch" if not retries else "patch-retry",
                        args={
                            "operations": [
                                {
                                    "op": "replace",
                                    "block_id": focus["block_id"],
                                    "expected_revision": focus["revision"],
                                    "block": {
                                        "type": "text",
                                        "content": "Rewritten after the drawing landed.",
                                        "style": "default",
                                    },
                                }
                            ]
                        },
                    )
                ]
            )
        return ModelResponse(
            parts=[ToolCallPart(tool_name=info.output_tools[0].name, tool_call_id="done", args=COMPLETION)]
        )

    def tutor_fn(messages: list[ModelMessage], _: AgentInfo) -> ModelResponse:
        count = _tool_return_count(messages, "revise_canvas")
        if count < 2:
            return ModelResponse(
                parts=[
                    ToolCallPart(
                        tool_name="revise_canvas",
                        tool_call_id=f"revise-{count}",
                        args={
                            "revision": {
                                "block_ids": [str(focus_id)],
                                "source_policy": "grounded",
                            }
                        },
                    )
                ]
            )
        reports.append(_latest_report(messages))
        return ModelResponse(parts=[TextPart("Rewritten.")])

    deps = _deps(seed, services, FunctionModel(composer_fn))
    deps.canvas.expected_canvas_version = live_version - 1

    await tutor_agent.run(
        "Simplify the first block.",
        deps=deps,
        model=FunctionModel(tutor_fn),
    )

    assert retries, "a stale canvas version must come back to the model instead of ending the patch"
    retry = retries[0].casefold()
    assert "retry" in retry, f"the conflict must name the next step, not only the fact: {retries[0]}"
    assert f"version {live_version}" in retry, f"the retry must name the live version: {retries[0]}"
    assert reports and reports[0]["status"] == "completed", (
        f"the retried patch must land: {reports[0] if reports else 'no report'}"
    )
    assert reports[0]["block_ids"] == [str(focus_id)]
    assert deps.canvas.expected_canvas_version == live_version + 1
