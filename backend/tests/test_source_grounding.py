import asyncio
import json
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

import pytest
from pydantic_ai.messages import (
    ModelMessage,
    ModelMessagesTypeAdapter,
    ModelRequest,
    ModelResponse,
    RetryPromptPart,
    TextPart,
    ToolCallPart,
    ToolReturnPart,
    UserPromptPart,
)
from pydantic_ai.models.function import AgentInfo, FunctionModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.agents.deps import (
    AgentServices,
    AppDeps,
    CancellationToken,
    CanvasRunState,
    SourceManifestItem,
    StudySnapshot,
    ToolAvailability,
    TopicPlanItemProjection,
    TopicPlanProjection,
    TopicProjection,
)
from app.agents.models import ModelBinding
from app.agents.planner.schemas import PlanPageRange
from app.agents.tutor.agent import tutor_agent
from app.agents.tutor.prompts import TUTOR_SYSTEM_PROMPT
from app.canvas.models import CanvasBlock
from app.canvas.schemas import AppendOperation, PatchCommand, SourceRef, TextBlock
from app.canvas.service import CanvasInspectorService, apply_patch
from app.core.exceptions import BadRequestError
from app.core.models import User
from app.core.wake_channel import InMemoryStudyEventBus
from app.memory.service import MemoryService
from app.plans.schemas import PlanDraftReceipt
from app.plans.service import CoverageService, PlanService
from app.runs.commands import RunCommands
from app.runs.lifecycle import LifecycleCanvasPatchService, LifecycleIllustrationService
from app.runs.tasks import RunControl
from app.sources.ingestion import SourceIngestionService
from app.sources.models import Source, SourcePage
from app.sources.schemas import SourceReadResult
from app.sources.service import READ_PAGES_LIMIT, SourceService, prepare_source
from app.sources.storage import AssetStorage
from app.studies.models import Study
from app.studies.projection import build_study_projection
from tests.fixtures.decks import synthetic_pptx

MAX_BYTES = 50 * 1024 * 1024


def _factory(db_session: AsyncSession) -> async_sessionmaker[AsyncSession]:
    bind = db_session.bind
    assert bind is not None
    return async_sessionmaker(bind, expire_on_commit=False)


def _services(factory, storage, bus, grounding_token_budget: int = 12_000) -> AgentServices:
    return AgentServices(
        canvas=LifecycleCanvasPatchService(factory),
        canvas_inspector=CanvasInspectorService(factory),
        illustrations=LifecycleIllustrationService(factory),
        memory=MemoryService(session_factory=factory, wake_channel=bus),
        coverage=CoverageService(session_factory=factory, wake_channel=bus),
        plans=PlanService(session_factory=factory, wake_channel=bus),
        sources=SourceService(
            session_factory=factory,
            storage=storage,
            grounding_token_budget=grounding_token_budget,
        ),
    )


def _snapshot(
    study_id: UUID,
    user_id: UUID,
    source_manifest: tuple[SourceManifestItem, ...] = (),
    *,
    topic: TopicProjection | None = None,
) -> StudySnapshot:
    return StudySnapshot(
        study_id=study_id,
        user_id=user_id,
        topic_id=None if topic is None else topic.id,
        title="Grounded study",
        language="en",
        canvas_version=0,
        current_date=datetime.now(UTC).date(),
        thread_summary=None,
        source_manifest=source_manifest,
        user_memory=(),
        topic_memory=(),
        topic=topic,
        canvas_digest=(),
        interaction_signals=(),
        pinned_block=None,
    )


async def _ready_study(
    factory: async_sessionmaker[AsyncSession],
    storage: AssetStorage,
    bus: InMemoryStudyEventBus,
) -> tuple[UUID, UUID, UUID]:
    async with factory() as session, session.begin():
        user = User()
        session.add(user)
        await session.flush()
        user_id = user.id
    study_id = uuid4()
    source = prepare_source(
        storage,
        user_id=user_id,
        study_id=study_id,
        filename="deck.pptx",
        content=synthetic_pptx(),
        max_bytes=MAX_BYTES,
    )
    created = await RunCommands(session_factory=factory, wake_channel=bus).create_study_with_source(
        study_id=study_id,
        user_id=user_id,
        message="teach me this deck",
        source=source,
    )
    run_id = await SourceIngestionService(
        session_factory=factory,
        storage=storage,
        wake_channel=bus,
        max_bytes=MAX_BYTES,
        max_pages=300,
        timeout_seconds=30.0,
    ).run_ingestion(created.source_id, RunControl())
    assert run_id is not None and run_id == created.run_id
    return study_id, created.source_id, run_id


async def test_grounding_pack_contains_the_ready_deck_pages(db_session: AsyncSession, tmp_path) -> None:
    factory = _factory(db_session)
    storage = AssetStorage(str(tmp_path))
    bus = InMemoryStudyEventBus()
    study_id, source_id, _run = await _ready_study(factory, storage, bus)

    service = SourceService(session_factory=factory, storage=storage, grounding_token_budget=12_000)
    slices = (await service.grounding_pack(study_id=study_id)).pages

    assert {slice_.page_number for slice_ in slices} == {1, 2, 3}
    assert all(slice_.source_id == source_id for slice_ in slices)
    assert any("Photosynthesis" in slice_.content for slice_ in slices)

    tight = SourceService(session_factory=factory, storage=storage, grounding_token_budget=1)
    assert len((await tight.grounding_pack(study_id=study_id)).pages) == 1


async def test_multiple_sources_share_the_budget_in_upload_order(
    db_session: AsyncSession,
    tmp_path,
) -> None:
    factory = _factory(db_session)
    storage = AssetStorage(str(tmp_path))
    now = datetime.now(UTC)
    async with factory() as session, session.begin():
        user = User()
        session.add(user)
        await session.flush()
        user_id = user.id
        study = Study(
            user_id=user_id,
            title="Ordered sources",
            language="en",
            canvas_version=0,
            last_activity_at=now,
        )
        session.add(study)
        await session.flush()
        first = Source(
            user_id=user_id,
            study_id=study.id,
            filename="first.pdf",
            storage_key="first.pdf",
            mime="application/pdf",
            bytes=1,
            content_hash="first",
            status="ready",
            page_count=1,
            created_at=now,
        )
        second = Source(
            user_id=user_id,
            study_id=study.id,
            filename="second.pdf",
            storage_key="second.pdf",
            mime="application/pdf",
            bytes=1,
            content_hash="second",
            status="ready",
            page_count=1,
            created_at=now + timedelta(microseconds=1),
        )
        session.add_all([first, second])
        await session.flush()
        session.add_all(
            [
                SourcePage(
                    source_id=first.id,
                    number=1,
                    title=None,
                    text="first source",
                    notes=None,
                    token_count=5,
                ),
                SourcePage(
                    source_id=second.id,
                    number=1,
                    title=None,
                    text="second source",
                    notes=None,
                    token_count=5,
                ),
            ]
        )
        study_id = study.id
        first_id = first.id
        second_id = second.id

    tight = SourceService(session_factory=factory, storage=storage, grounding_token_budget=5)
    tight_pack = await tight.grounding_pack(study_id=study_id)
    assert [page.source_id for page in tight_pack.pages] == [first_id]
    assert tight_pack.omitted == ((second_id, 1),)

    full = SourceService(session_factory=factory, storage=storage, grounding_token_budget=10)
    full_pack = await full.grounding_pack(study_id=study_id)
    assert [page.source_id for page in full_pack.pages] == [first_id, second_id]


async def test_patch_with_a_nonexistent_source_page_is_rejected(db_session: AsyncSession, tmp_path) -> None:
    factory = _factory(db_session)
    storage = AssetStorage(str(tmp_path))
    bus = InMemoryStudyEventBus()
    study_id, source_id, run_id = await _ready_study(factory, storage, bus)

    command = PatchCommand(
        command_id=uuid4(),
        study_id=study_id,
        run_id=run_id,
        origin="composer",
        expected_canvas_version=0,
        operations=(
            AppendOperation(
                blocks=(
                    TextBlock(
                        content="A claim attributed to a page that does not exist.",
                        source_refs=(SourceRef(source_id=source_id, page_number=999),),
                    ),
                )
            ),
        ),
    )
    async with factory() as session:
        with pytest.raises(BadRequestError) as excinfo:
            await apply_patch(command, session=session, wake_channel=bus)
    assert "source reference" in excinfo.value.message


async def test_a_source_ref_to_a_study_page_omitted_from_this_composition_is_rejected(
    db_session: AsyncSession, tmp_path
) -> None:
    factory = _factory(db_session)
    storage = AssetStorage(str(tmp_path))
    bus = InMemoryStudyEventBus()
    study_id, source_id, run_id = await _ready_study(factory, storage, bus)
    retries: list[str] = []
    given_pages: list[set[int]] = []

    def tutor_fn(messages: list[ModelMessage], _: AgentInfo) -> ModelResponse:
        from app.runs.executor import _tool_return_count

        if _tool_return_count(messages, "compose_canvas") == 0:
            return ModelResponse(
                parts=[
                    ToolCallPart(
                        tool_name="compose_canvas",
                        tool_call_id="compose",
                        args={
                            "brief": {
                                "schema_version": 1,
                                "objective": "Teach the uploaded deck grounded in its pages.",
                                "depth": "standard",
                                "audience": {
                                    "level": "beginner",
                                    "language": "en",
                                },
                                "constraints": [],
                                "style_contract": [],
                                "block_count": {"minimum": 3, "maximum": 5},
                                "plan_item": None,
                                "focus_blocks": [],
                                "source_policy": "grounded",
                            }
                        },
                    )
                ]
            )
        return ModelResponse(parts=[TextPart("Grounded in the pages this composition was given.")])

    def composer_fn(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        from app.runs.executor import _current_user_prompt, _tool_return_count

        retries.extend(
            str(part.content)
            for message in messages
            if isinstance(message, ModelRequest)
            for part in message.parts
            if isinstance(part, RetryPromptPart) and str(part.content) not in retries
        )
        grounding = (
            json.loads((_current_user_prompt(messages) or "{}").split("\n<learner_memory>", 1)[0]).get(
                "grounding"
            )
            or []
        )
        if not given_pages:
            given_pages.append({page["source_ref"]["page_number"] for page in grounding})
        if _tool_return_count(messages, "apply_canvas_patch") == 0 and not retries:
            return ModelResponse(
                parts=[
                    ToolCallPart(
                        tool_name="apply_canvas_patch",
                        tool_call_id="omitted",
                        args={
                            "operations": [
                                {
                                    "op": "append",
                                    "blocks": [
                                        {
                                            "type": "text",
                                            "content": "Cited from a page this composition was not given.",
                                            "style": "default",
                                            "source_refs": [
                                                {
                                                    "source_id": str(source_id),
                                                    "page_number": 2,
                                                }
                                            ],
                                        }
                                    ],
                                }
                            ]
                        },
                    )
                ]
            )
        if _tool_return_count(messages, "apply_canvas_patch") == 0:
            return ModelResponse(
                parts=[
                    ToolCallPart(
                        tool_name="apply_canvas_patch",
                        tool_call_id="given",
                        args={
                            "operations": [
                                {
                                    "op": "append",
                                    "blocks": [
                                        {
                                            "type": "text",
                                            "content": "Straight from a page this composition was given.",
                                            "style": "default",
                                            "source_refs": [grounding[0]["source_ref"]],
                                        }
                                    ],
                                }
                            ]
                        },
                    )
                ]
            )
        return ModelResponse(
            parts=[
                ToolCallPart(
                    tool_name=info.output_tools[0].name,
                    tool_call_id="done",
                    args={
                        "schema_version": 1,
                        "claimed_status": "completed",
                        "claimed_block_ids": [],
                        "claimed_failures": [],
                        "addressed_objectives": ["Teach from the given pages."],
                    },
                )
            ]
        )

    deps = AppDeps(
        study=_snapshot(study_id, (await _owner(factory, study_id))),
        services=_services(factory, storage, bus, grounding_token_budget=1),
        run_id=run_id,
        cancellation=CancellationToken(asyncio.Event(), asyncio.Event()),
        event_emitter=bus,
        composer_model=ModelBinding(model=FunctionModel(composer_fn), settings={"thinking": "low"}),
        planner_model=ModelBinding(model=FunctionModel(composer_fn), settings={"thinking": "xhigh"}),
        canvas=CanvasRunState(expected_canvas_version=0),
        tool_availability=ToolAvailability(topic_id=None, has_source=True),
    )

    await tutor_agent.run("Teach me this deck.", deps=deps, model=FunctionModel(tutor_fn))

    assert given_pages and given_pages[0] == {1}, (
        "this composition must have been given page 1 and not page 2"
    )
    async with factory() as session:
        study_pages = set(
            (await session.scalars(select(SourcePage.number).where(SourcePage.source_id == source_id))).all()
        )
        blocks = (
            await session.scalars(
                select(CanvasBlock).where(CanvasBlock.study_id == study_id).order_by(CanvasBlock.position)
            )
        ).all()
    assert 2 in study_pages, "the omitted page must still exist on the Study"
    assert retries, "citing a Study page omitted from this pack must come back as a retryable mistake"
    assert str(source_id) in retries[0] and "2" in retries[0], (
        f"the retry must name the omitted page, not only the rule it broke: {retries[0]}"
    )
    cited = {(ref["source_id"], ref["page_number"]) for block in blocks for ref in (block.source_refs or [])}
    assert cited == {(str(source_id), 1)}, (
        "the omitted page must be rejected; a page this composition was given must still commit"
    )


async def test_composer_receives_grounding_and_marks_supplemental_blocks(
    db_session: AsyncSession, tmp_path
) -> None:
    factory = _factory(db_session)
    storage = AssetStorage(str(tmp_path))
    bus = InMemoryStudyEventBus()
    study_id, source_id, run_id = await _ready_study(factory, storage, bus)
    seen_grounding: list[Any] = []

    def tutor_fn(messages: list[ModelMessage], _: AgentInfo) -> ModelResponse:
        from app.runs.executor import _tool_return_count

        if _tool_return_count(messages, "compose_canvas") == 0:
            brief = {
                "schema_version": 1,
                "objective": "Teach the uploaded deck grounded in its pages.",
                "depth": "standard",
                "audience": {"level": "beginner", "language": "en"},
                "constraints": [],
                "style_contract": ["Ground claims in the deck."],
                "block_count": {"minimum": 3, "maximum": 5},
                "plan_item": None,
                "focus_blocks": [],
                "source_policy": "grounded",
                "grounding": [],
            }
            return ModelResponse(
                parts=[
                    ToolCallPart(
                        tool_name="compose_canvas",
                        tool_call_id="compose",
                        args={"brief": brief},
                    )
                ]
            )
        return ModelResponse(parts=[TextPart("Grounded in your deck.")])

    def composer_fn(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        from app.runs.executor import _brief_grounding, _current_user_prompt, _tool_return_count

        grounding = _brief_grounding(_current_user_prompt(messages) or "")
        if _tool_return_count(messages, "apply_canvas_patch") == 0:
            seen_grounding.append(grounding)
            ref = grounding[0]["source_ref"]
            return ModelResponse(
                parts=[
                    ToolCallPart(
                        tool_name="apply_canvas_patch",
                        tool_call_id="patch",
                        args={
                            "operations": [
                                {
                                    "op": "append",
                                    "blocks": [
                                        {
                                            "type": "text",
                                            "content": "Straight from the slides.",
                                            "style": "default",
                                            "source_refs": [ref],
                                        },
                                        {
                                            "type": "callout",
                                            "variant": "tip",
                                            "title": "Beyond the deck",
                                            "content": "Supplemental knowledge, carrying no source refs.",
                                        },
                                    ],
                                }
                            ]
                        },
                    )
                ]
            )
        return ModelResponse(
            parts=[
                ToolCallPart(
                    tool_name=info.output_tools[0].name,
                    tool_call_id="done",
                    args={
                        "schema_version": 1,
                        "claimed_status": "completed",
                        "claimed_block_ids": [],
                        "claimed_failures": [],
                        "addressed_objectives": ["Teach the deck."],
                    },
                )
            ]
        )

    deps = AppDeps(
        study=_snapshot(study_id, (await _owner(factory, study_id))),
        services=_services(factory, storage, bus),
        run_id=run_id,
        cancellation=CancellationToken(asyncio.Event(), asyncio.Event()),
        event_emitter=bus,
        composer_model=ModelBinding(model=FunctionModel(composer_fn), settings={"thinking": "low"}),
        planner_model=ModelBinding(model=FunctionModel(composer_fn), settings={"thinking": "xhigh"}),
        canvas=CanvasRunState(expected_canvas_version=0),
        tool_availability=ToolAvailability(topic_id=None, has_source=True),
    )

    await tutor_agent.run("Teach me this deck.", deps=deps, model=FunctionModel(tutor_fn))

    assert seen_grounding and {page["source_ref"]["page_number"] for page in seen_grounding[0]} == {1, 2, 3}
    async with factory() as session:
        blocks = (
            await session.scalars(
                select(CanvasBlock).where(CanvasBlock.study_id == study_id).order_by(CanvasBlock.position)
            )
        ).all()
    grounded = [block for block in blocks if block.source_refs]
    supplemental = [block for block in blocks if block.type == "callout" and not block.source_refs]
    assert grounded
    refs = grounded[0].source_refs
    assert refs and refs[0]["source_id"] == str(source_id)
    assert supplemental


async def test_planner_brief_carries_the_deck_grounding(db_session: AsyncSession, tmp_path) -> None:
    factory = _factory(db_session)
    storage = AssetStorage(str(tmp_path))
    bus = InMemoryStudyEventBus()
    study_id, source_id, run_id = await _ready_study(factory, storage, bus)
    seen_grounding: list[Any] = []

    def tutor_fn(messages: list[ModelMessage], _: AgentInfo) -> ModelResponse:
        from app.runs.executor import _tool_return_count

        if _tool_return_count(messages, "draft_plan") == 0:
            return ModelResponse(
                parts=[
                    ToolCallPart(
                        tool_name="draft_plan",
                        tool_call_id="draft",
                        args={
                            "request": {
                                "goal": "Master the deck",
                                "constraints": [],
                                "source_ids": [str(source_id)],
                            }
                        },
                    )
                ]
            )
        return ModelResponse(parts=[TextPart("Here is your plan.")])

    def planner_fn(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        from app.runs.executor import _current_user_prompt

        brief = json.loads((_current_user_prompt(messages) or "{}").split("\n<learner_memory>", 1)[0])
        seen_grounding.append(brief.get("grounding", []))
        return ModelResponse(
            parts=[
                ToolCallPart(
                    tool_name=info.output_tools[0].name,
                    tool_call_id="plan",
                    args={
                        "schema_version": 1,
                        "title": "Deck path",
                        "overview": "Follow the deck from foundations onward.",
                        "items": [
                            {
                                "item_key": "foundations",
                                "title": "Foundations",
                                "objective": "Cover the opening slides.",
                                "prerequisites": [],
                                "page_ranges": [
                                    {"source_id": str(source_id), "start_page": 1, "end_page": 2}
                                ],
                            }
                        ],
                    },
                )
            ]
        )

    manifest = (SourceManifestItem(id=source_id, filename="deck.pptx", status="ready", page_count=3),)
    deps = AppDeps(
        study=_snapshot(study_id, (await _owner(factory, study_id)), manifest),
        services=_services(factory, storage, bus),
        run_id=run_id,
        cancellation=CancellationToken(asyncio.Event(), asyncio.Event()),
        event_emitter=bus,
        composer_model=ModelBinding(model=FunctionModel(planner_fn), settings={"thinking": "low"}),
        planner_model=ModelBinding(model=FunctionModel(planner_fn), settings={"thinking": "xhigh"}),
        canvas=CanvasRunState(expected_canvas_version=0),
        tool_availability=ToolAvailability(topic_id=None, has_source=True),
    )

    await tutor_agent.run("Draft a plan from my deck.", deps=deps, model=FunctionModel(tutor_fn))

    assert seen_grounding and {page["page_number"] for page in seen_grounding[0]} == {1, 2, 3}


def _draft_receipt(messages: list[ModelMessage]) -> PlanDraftReceipt:
    for message in reversed(messages):
        if not isinstance(message, ModelRequest):
            continue
        for part in reversed(message.parts):
            if isinstance(part, ToolReturnPart) and part.tool_name == "draft_plan":
                assert isinstance(part.content, PlanDraftReceipt), part.content
                return part.content
    raise AssertionError("draft_plan never returned")


async def test_a_plan_revision_keeps_the_deck_a_draft_chose_not_to_map(
    db_session: AsyncSession, tmp_path
) -> None:
    factory = _factory(db_session)
    storage = AssetStorage(str(tmp_path))
    bus = InMemoryStudyEventBus()
    study_id, source_id, run_id = await _ready_study(factory, storage, bus)
    briefs: list[dict[str, Any]] = []

    def tutor_fn(messages: list[ModelMessage], _: AgentInfo) -> ModelResponse:
        from app.runs.executor import _tool_return_count

        if _tool_return_count(messages, "draft_plan") == 0:
            return ModelResponse(
                parts=[
                    ToolCallPart(
                        tool_name="draft_plan",
                        tool_call_id="draft",
                        args={
                            "request": {
                                "goal": "Master the deck",
                                "constraints": [],
                                "source_ids": [str(source_id)],
                            }
                        },
                    )
                ]
            )
        if _tool_return_count(messages, "revise_plan") == 0:
            receipt = _draft_receipt(messages)
            return ModelResponse(
                parts=[
                    ToolCallPart(
                        tool_name="revise_plan",
                        tool_call_id="revise",
                        args={
                            "request": {
                                "plan_id": str(receipt.plan_id),
                                "expected_version": receipt.version,
                                "feedback": "Split the first item in two.",
                            }
                        },
                    )
                ]
            )
        return ModelResponse(parts=[TextPart("Updated.")])

    def planner_fn(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        from app.runs.executor import _current_user_prompt

        brief = json.loads((_current_user_prompt(messages) or "{}").split("\n<learner_memory>", 1)[0])
        briefs.append(brief)
        return ModelResponse(
            parts=[
                ToolCallPart(
                    tool_name=info.output_tools[0].name,
                    tool_call_id="plan",
                    args={
                        "schema_version": 1,
                        "title": "Deck path",
                        "overview": "Follow the deck from foundations onward.",
                        "items": [
                            {
                                "item_key": "foundations",
                                "title": "Foundations",
                                "objective": "Cover the opening slides.",
                                "prerequisites": [],
                                # Empty page_ranges is a permitted, correct answer.
                                "page_ranges": [],
                            }
                        ],
                    },
                )
            ]
        )

    manifest = (SourceManifestItem(id=source_id, filename="deck.pptx", status="ready", page_count=3),)
    deps = AppDeps(
        study=_snapshot(study_id, (await _owner(factory, study_id)), manifest),
        services=_services(factory, storage, bus),
        run_id=run_id,
        cancellation=CancellationToken(asyncio.Event(), asyncio.Event()),
        event_emitter=bus,
        composer_model=ModelBinding(model=FunctionModel(planner_fn), settings={"thinking": "low"}),
        planner_model=ModelBinding(model=FunctionModel(planner_fn), settings={"thinking": "xhigh"}),
        canvas=CanvasRunState(expected_canvas_version=0),
        tool_availability=ToolAvailability(topic_id=None, has_source=True),
    )

    await tutor_agent.run("Draft it, then split the first item.", deps=deps, model=FunctionModel(tutor_fn))

    assert len(briefs) == 2, "the revision must reach the Planner"
    assert [source["id"] for source in briefs[0]["source_manifest"]] == [str(source_id)]
    assert [source["id"] for source in briefs[1]["source_manifest"]] == [str(source_id)], (
        "a revision of a deck-based plan must still be a deck-based plan"
    )
    assert briefs[1]["grounding"], "and the deck's pages must still reach it"


async def test_a_plan_revision_keeps_the_constraints_the_draft_was_built_under(
    db_session: AsyncSession, tmp_path
) -> None:
    factory = _factory(db_session)
    storage = AssetStorage(str(tmp_path))
    bus = InMemoryStudyEventBus()
    study_id, source_id, run_id = await _ready_study(factory, storage, bus)
    briefs: list[dict[str, Any]] = []
    constraints = ["weekend only", "no proofs"]

    def tutor_fn(messages: list[ModelMessage], _: AgentInfo) -> ModelResponse:
        from app.runs.executor import _tool_return_count

        if _tool_return_count(messages, "draft_plan") == 0:
            return ModelResponse(
                parts=[
                    ToolCallPart(
                        tool_name="draft_plan",
                        tool_call_id="draft",
                        args={
                            "request": {
                                "goal": "Master the deck",
                                "constraints": constraints,
                                "source_ids": [str(source_id)],
                            }
                        },
                    )
                ]
            )
        if _tool_return_count(messages, "revise_plan") == 0:
            receipt = _draft_receipt(messages)
            return ModelResponse(
                parts=[
                    ToolCallPart(
                        tool_name="revise_plan",
                        tool_call_id="revise",
                        args={
                            "request": {
                                "plan_id": str(receipt.plan_id),
                                "expected_version": receipt.version,
                                "feedback": "Reorder these two.",
                            }
                        },
                    )
                ]
            )
        return ModelResponse(parts=[TextPart("Updated.")])

    def planner_fn(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        from app.runs.executor import _current_user_prompt

        briefs.append(json.loads((_current_user_prompt(messages) or "{}").split("\n<learner_memory>", 1)[0]))
        return ModelResponse(
            parts=[
                ToolCallPart(
                    tool_name=info.output_tools[0].name,
                    tool_call_id="plan",
                    args={
                        "schema_version": 1,
                        "title": "Deck path",
                        "overview": "Follow the deck from foundations onward.",
                        "items": [
                            {
                                "item_key": "foundations",
                                "title": "Foundations",
                                "objective": "Cover the opening slides.",
                                "prerequisites": [],
                                "page_ranges": [],
                            },
                            {
                                "item_key": "application",
                                "title": "Application",
                                "objective": "Use the model on a representative case.",
                                "prerequisites": ["foundations"],
                                "page_ranges": [],
                            },
                        ],
                    },
                )
            ]
        )

    services = _services(factory, storage, bus)
    user_id = await _owner(factory, study_id)
    manifest = (SourceManifestItem(id=source_id, filename="deck.pptx", status="ready", page_count=3),)
    deps = AppDeps(
        study=_snapshot(study_id, user_id, manifest),
        services=services,
        run_id=run_id,
        cancellation=CancellationToken(asyncio.Event(), asyncio.Event()),
        event_emitter=bus,
        composer_model=ModelBinding(model=FunctionModel(planner_fn), settings={"thinking": "low"}),
        planner_model=ModelBinding(model=FunctionModel(planner_fn), settings={"thinking": "xhigh"}),
        canvas=CanvasRunState(expected_canvas_version=0),
        tool_availability=ToolAvailability(topic_id=None, has_source=True),
    )

    result = await tutor_agent.run(
        "Draft it, then reorder these two.", deps=deps, model=FunctionModel(tutor_fn)
    )

    assert len(briefs) == 2, "the revision must reach the Planner"
    assert briefs[0]["constraints"] == constraints
    assert briefs[1]["constraints"] == constraints, (
        "a revision must still be briefed under the constraints the draft was built under"
    )
    receipt = _draft_receipt(result.all_messages())
    _, snapshot = await services.plans.latest_draft(
        study_id=study_id, user_id=user_id, plan_id=receipt.plan_id
    )
    assert snapshot.constraints == tuple(constraints)


async def test_the_planner_brief_counts_the_pages_the_pack_dropped(
    db_session: AsyncSession, tmp_path
) -> None:
    factory = _factory(db_session)
    storage = AssetStorage(str(tmp_path))
    bus = InMemoryStudyEventBus()
    study_id, source_id, run_id = await _ready_study(factory, storage, bus)
    seen_briefs: list[dict[str, Any]] = []

    def tutor_fn(messages: list[ModelMessage], _: AgentInfo) -> ModelResponse:
        from app.runs.executor import _tool_return_count

        if _tool_return_count(messages, "draft_plan") == 0:
            return ModelResponse(
                parts=[
                    ToolCallPart(
                        tool_name="draft_plan",
                        tool_call_id="draft",
                        args={
                            "request": {
                                "goal": "Master the deck",
                                "constraints": [],
                                "source_ids": [str(source_id)],
                            }
                        },
                    )
                ]
            )
        return ModelResponse(parts=[TextPart("Here is your plan.")])

    def planner_fn(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        from app.runs.executor import _current_user_prompt

        seen_briefs.append(
            json.loads((_current_user_prompt(messages) or "{}").split("\n<learner_memory>", 1)[0])
        )
        return ModelResponse(
            parts=[
                ToolCallPart(
                    tool_name=info.output_tools[0].name,
                    tool_call_id="plan",
                    args={
                        "schema_version": 1,
                        "title": "Deck path",
                        "overview": "Follow the deck from foundations onward.",
                        "items": [
                            {
                                "item_key": "foundations",
                                "title": "Foundations",
                                "objective": "Cover the opening slides.",
                                "prerequisites": [],
                                "page_ranges": [],
                            }
                        ],
                    },
                )
            ]
        )

    manifest = (SourceManifestItem(id=source_id, filename="deck.pptx", status="ready", page_count=3),)
    deps = AppDeps(
        study=_snapshot(study_id, (await _owner(factory, study_id)), manifest),
        # A budget the deck's first page already overruns, so two of its three pages never arrive.
        services=_services(factory, storage, bus, grounding_token_budget=1),
        run_id=run_id,
        cancellation=CancellationToken(asyncio.Event(), asyncio.Event()),
        event_emitter=bus,
        composer_model=ModelBinding(model=FunctionModel(planner_fn), settings={"thinking": "low"}),
        planner_model=ModelBinding(model=FunctionModel(planner_fn), settings={"thinking": "xhigh"}),
        canvas=CanvasRunState(expected_canvas_version=0),
        tool_availability=ToolAvailability(topic_id=None, has_source=True),
    )

    await tutor_agent.run("Draft a plan from my deck.", deps=deps, model=FunctionModel(tutor_fn))

    assert seen_briefs, "the Planner never received a brief"
    assert len(seen_briefs[0]["grounding"]) == 1
    assert seen_briefs[0]["grounding_omitted_pages"] == 2, (
        "a Planner reading a truncated deck must not read the truncation as a coverage gap"
    )


async def _owner(factory: async_sessionmaker[AsyncSession], study_id: UUID) -> UUID:
    async with factory() as session:
        owner = await session.scalar(select(Study.user_id).where(Study.id == study_id))
    assert owner is not None
    return owner


async def test_a_required_page_survives_truncation_and_the_pack_counts_what_it_dropped(
    db_session: AsyncSession, tmp_path
) -> None:
    factory = _factory(db_session)
    storage = AssetStorage(str(tmp_path))
    bus = InMemoryStudyEventBus()
    study_id, source_id, _run = await _ready_study(factory, storage, bus)

    tight = SourceService(session_factory=factory, storage=storage, grounding_token_budget=1)
    pack = await tight.grounding_pack(study_id=study_id, required_pages=frozenset({(source_id, 3)}))

    assert [slice_.page_number for slice_ in pack.pages] == [3]
    assert pack.omitted_pages == 2
    assert pack.omitted == ((source_id, 1), (source_id, 2))

    whole_deck = await tight.grounding_pack(study_id=study_id)
    assert [slice_.page_number for slice_ in whole_deck.pages] == [1]
    assert whole_deck.omitted == ((source_id, 2), (source_id, 3))

    whole = SourceService(session_factory=factory, storage=storage, grounding_token_budget=12_000)
    assert (await whole.grounding_pack(study_id=study_id)).omitted_pages == 0


async def test_compose_grounds_a_plan_item_in_the_pages_the_assignment_mapped(
    db_session: AsyncSession, tmp_path
) -> None:
    factory = _factory(db_session)
    storage = AssetStorage(str(tmp_path))
    bus = InMemoryStudyEventBus()
    study_id, source_id, run_id = await _ready_study(factory, storage, bus)
    seen_briefs: list[dict[str, Any]] = []

    def tutor_fn(messages: list[ModelMessage], _: AgentInfo) -> ModelResponse:
        from app.runs.executor import _tool_return_count

        if _tool_return_count(messages, "compose_canvas") == 0:
            return ModelResponse(
                parts=[
                    ToolCallPart(
                        tool_name="compose_canvas",
                        tool_call_id="compose",
                        args={
                            "brief": {
                                "schema_version": 1,
                                "objective": "Explain why carbon fixation is the first step.",
                                "depth": "standard",
                                "audience": {"level": "beginner", "language": "en"},
                                "constraints": [],
                                "style_contract": [],
                                "block_count": {"minimum": 3, "maximum": 5},
                                "plan_item": None,
                                "focus_blocks": [],
                                "source_policy": "grounded",
                            }
                        },
                    )
                ]
            )
        return ModelResponse(parts=[TextPart("Grounded in the assignment's slides.")])

    def composer_fn(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        from app.runs.executor import _current_user_prompt

        seen_briefs.append(
            json.loads((_current_user_prompt(messages) or "{}").split("\n<learner_memory>", 1)[0])
        )
        return ModelResponse(
            parts=[
                ToolCallPart(
                    tool_name=info.output_tools[0].name,
                    tool_call_id="done",
                    args={
                        "schema_version": 1,
                        "claimed_status": "failed",
                        "claimed_block_ids": [],
                        "claimed_failures": [],
                        "addressed_objectives": ["Nothing: the pages did not support it."],
                    },
                )
            ]
        )

    topic_id = uuid4()
    assignment = TopicPlanItemProjection(
        plan_item_id=uuid4(),
        item_key="calvin_cycle",
        title="The Calvin cycle",
        objective="Explain carbon fixation from the later slides.",
        prerequisites=(),
        page_ranges=(PlanPageRange(source_id=source_id, start_page=3, end_page=3),),
        coverage="in_progress",
    )
    plan_constraints = ("Connect each step to the carbon molecule it changes.",)
    plan = TopicPlanProjection(
        id=uuid4(),
        version=1,
        title="Photosynthesis",
        overview="Follow carbon through the cycle.",
        constraints=plan_constraints,
        items=(assignment,),
    )
    deps = AppDeps(
        study=_snapshot(
            study_id,
            await _owner(factory, study_id),
            (SourceManifestItem(id=source_id, filename="deck.pptx", status="ready", page_count=3),),
            topic=TopicProjection(
                id=topic_id,
                goal="Master the deck",
                plan=plan,
                current_assignment=assignment,
            ),
        ),
        # A budget the opening slide already overruns: without the assignment's page_ranges as the
        # selector, page 3 is exactly what prefix truncation throws away.
        services=_services(factory, storage, bus, grounding_token_budget=1),
        run_id=run_id,
        cancellation=CancellationToken(asyncio.Event(), asyncio.Event()),
        event_emitter=bus,
        composer_model=ModelBinding(model=FunctionModel(composer_fn), settings={"thinking": "low"}),
        planner_model=ModelBinding(model=FunctionModel(composer_fn), settings={"thinking": "xhigh"}),
        canvas=CanvasRunState(expected_canvas_version=0),
        tool_availability=ToolAvailability(topic_id=topic_id, has_source=True),
    )

    await tutor_agent.run("Teach this lesson.", deps=deps, model=FunctionModel(tutor_fn))

    assert seen_briefs, "the Composer never received a brief"
    grounding = seen_briefs[0]["grounding"]
    assert [page["source_ref"]["page_number"] for page in grounding] == [3]
    assert "Calvin" in grounding[0]["content"], "the mapped slide, not the opening of the deck"
    assert seen_briefs[0]["objective"] == "Explain why carbon fixation is the first step."
    assert seen_briefs[0]["plan_item"]["objective"] == assignment.objective
    assert seen_briefs[0]["plan_constraints"] == list(plan_constraints)


async def test_first_lesson_compose_copies_the_assignment_onto_plan_item(
    db_session: AsyncSession, tmp_path
) -> None:
    factory = _factory(db_session)
    storage = AssetStorage(str(tmp_path))
    bus = InMemoryStudyEventBus()
    study_id, source_id, run_id = await _ready_study(factory, storage, bus)
    seen_briefs: list[dict[str, Any]] = []

    def tutor_fn(messages: list[ModelMessage], _: AgentInfo) -> ModelResponse:
        from app.runs.executor import _tool_return_count

        if _tool_return_count(messages, "compose_canvas") == 0:
            return ModelResponse(
                parts=[
                    ToolCallPart(
                        tool_name="compose_canvas",
                        tool_call_id="compose",
                        args={
                            "brief": {
                                "schema_version": 1,
                                "objective": "Teach whatever seems nearby in the slides.",
                                "depth": "standard",
                                "audience": {"level": "beginner", "language": "en"},
                                "constraints": [],
                                "style_contract": [],
                                "block_count": {"minimum": 3, "maximum": 5},
                                "plan_item": None,
                                "focus_blocks": [],
                                "source_policy": "general_knowledge",
                            }
                        },
                    )
                ]
            )
        return ModelResponse(parts=[TextPart("The first lesson is on the canvas.")])

    def composer_fn(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        from app.runs.executor import _current_user_prompt

        seen_briefs.append(
            json.loads((_current_user_prompt(messages) or "{}").split("\n<learner_memory>", 1)[0])
        )
        return ModelResponse(
            parts=[
                ToolCallPart(
                    tool_name=info.output_tools[0].name,
                    tool_call_id="done",
                    args={
                        "schema_version": 1,
                        "claimed_status": "failed",
                        "claimed_block_ids": [],
                        "claimed_failures": [],
                        "addressed_objectives": ["Nothing: this run only inspects the brief."],
                    },
                )
            ]
        )

    topic_id = uuid4()
    assignment = TopicPlanItemProjection(
        plan_item_id=uuid4(),
        item_key="calvin_cycle",
        title="The Calvin cycle",
        objective="Explain carbon fixation from the later slides.",
        prerequisites=(),
        page_ranges=(PlanPageRange(source_id=source_id, start_page=3, end_page=3),),
        coverage="in_progress",
    )
    deps = AppDeps(
        study=_snapshot(
            study_id,
            await _owner(factory, study_id),
            (SourceManifestItem(id=source_id, filename="deck.pptx", status="ready", page_count=3),),
            topic=TopicProjection(id=topic_id, goal="Master the deck", current_assignment=assignment),
        ),
        services=_services(factory, storage, bus),
        run_id=run_id,
        cancellation=CancellationToken(asyncio.Event(), asyncio.Event()),
        event_emitter=bus,
        composer_model=ModelBinding(model=FunctionModel(composer_fn), settings={"thinking": "low"}),
        planner_model=ModelBinding(model=FunctionModel(composer_fn), settings={"thinking": "xhigh"}),
        canvas=CanvasRunState(expected_canvas_version=0),
        tool_availability=ToolAvailability(topic_id=topic_id, has_source=True),
    )

    # executor.py passes "" when the run has no StudyMessage; Pydantic AI skips None.
    await tutor_agent.run("", deps=deps, model=FunctionModel(tutor_fn))

    assert seen_briefs, "the Composer never received a brief"
    plan_item = seen_briefs[0]["plan_item"]
    assert plan_item is not None, "first-lesson brief had plan_item None while current_assignment existed"
    assert plan_item["item_key"] == assignment.item_key
    assert plan_item["title"] == assignment.title
    assert plan_item["objective"] == assignment.objective


async def test_a_page_the_tutor_read_by_hand_reaches_the_composer(db_session: AsyncSession, tmp_path) -> None:
    factory = _factory(db_session)
    storage = AssetStorage(str(tmp_path))
    bus = InMemoryStudyEventBus()
    study_id, source_id, run_id = await _ready_study(factory, storage, bus)
    seen_briefs: list[dict[str, Any]] = []

    def tutor_fn(messages: list[ModelMessage], _: AgentInfo) -> ModelResponse:
        from app.runs.executor import _tool_return_count

        if _tool_return_count(messages, "read_source_pages") == 0:
            return ModelResponse(
                parts=[
                    ToolCallPart(
                        tool_name="read_source_pages",
                        tool_call_id="read",
                        args={"request": {"source_id": str(source_id), "pages": [3]}},
                    )
                ]
            )
        if _tool_return_count(messages, "compose_canvas") == 0:
            return ModelResponse(
                parts=[
                    ToolCallPart(
                        tool_name="compose_canvas",
                        tool_call_id="compose",
                        args={
                            "brief": {
                                "schema_version": 1,
                                "objective": "Teach the Calvin cycle from the slide that covers it.",
                                "depth": "standard",
                                "audience": {"level": "beginner", "language": "en"},
                                "constraints": [],
                                "style_contract": [],
                                "block_count": {"minimum": 3, "maximum": 5},
                                "plan_item": None,
                                "focus_blocks": [],
                                "source_policy": "grounded",
                                "required_pages": [{"source_id": str(source_id), "page_number": 3}],
                            }
                        },
                    )
                ]
            )
        return ModelResponse(parts=[TextPart("Grounded in the slide you asked about.")])

    def composer_fn(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        from app.runs.executor import _current_user_prompt

        seen_briefs.append(
            json.loads((_current_user_prompt(messages) or "{}").split("\n<learner_memory>", 1)[0])
        )
        return ModelResponse(
            parts=[
                ToolCallPart(
                    tool_name=info.output_tools[0].name,
                    tool_call_id="done",
                    args={
                        "schema_version": 1,
                        "claimed_status": "failed",
                        "claimed_block_ids": [],
                        "claimed_failures": [],
                        "addressed_objectives": ["Nothing: the pages did not support it."],
                    },
                )
            ]
        )

    services = AgentServices(
        canvas=LifecycleCanvasPatchService(factory),
        canvas_inspector=CanvasInspectorService(factory),
        illustrations=LifecycleIllustrationService(factory),
        memory=MemoryService(session_factory=factory, wake_channel=bus),
        coverage=CoverageService(session_factory=factory, wake_channel=bus),
        plans=PlanService(session_factory=factory, wake_channel=bus),
        # A budget one page of the deck already overruns: without the hand-read page being required,
        # page 3 is exactly what the tail-first truncation throws away.
        sources=SourceService(session_factory=factory, storage=storage, grounding_token_budget=1),
    )
    deps = AppDeps(
        study=_snapshot(study_id, (await _owner(factory, study_id))),
        services=services,
        run_id=run_id,
        cancellation=CancellationToken(asyncio.Event(), asyncio.Event()),
        event_emitter=bus,
        composer_model=ModelBinding(model=FunctionModel(composer_fn), settings={"thinking": "low"}),
        planner_model=ModelBinding(model=FunctionModel(composer_fn), settings={"thinking": "xhigh"}),
        canvas=CanvasRunState(expected_canvas_version=0),
        tool_availability=ToolAvailability(topic_id=None, has_source=True),
    )

    await tutor_agent.run(
        "What does the deck say about the Calvin cycle?", deps=deps, model=FunctionModel(tutor_fn)
    )

    assert seen_briefs, "the Composer never received a brief"
    grounding = seen_briefs[0]["grounding"]
    assert [page["source_ref"]["page_number"] for page in grounding] == [3]
    assert "Calvin" in grounding[0]["content"], "the page's stored text, not the Tutor's transcription"
    assert seen_briefs[0]["grounding_omitted_pages"] == 2, (
        "a Composer told it is limited to its pages must know how many it was not given"
    )


async def test_a_this_turn_hand_read_reaches_the_composer_without_required_pages(
    db_session: AsyncSession, tmp_path
) -> None:
    factory = _factory(db_session)
    storage = AssetStorage(str(tmp_path))
    bus = InMemoryStudyEventBus()
    study_id, source_id, run_id = await _ready_study(factory, storage, bus)
    seen_briefs: list[dict[str, Any]] = []
    composer_payloads: list[str] = []

    def tutor_fn(messages: list[ModelMessage], _: AgentInfo) -> ModelResponse:
        from app.runs.executor import _tool_return_count

        if _tool_return_count(messages, "read_source_pages") == 0:
            return ModelResponse(
                parts=[
                    ToolCallPart(
                        tool_name="read_source_pages",
                        tool_call_id="read",
                        args={"request": {"source_id": str(source_id), "pages": [3]}},
                    )
                ]
            )
        if _tool_return_count(messages, "compose_canvas") == 0:
            return ModelResponse(
                parts=[
                    ToolCallPart(
                        tool_name="compose_canvas",
                        tool_call_id="compose",
                        args={
                            "brief": {
                                "schema_version": 1,
                                "objective": "Teach the Calvin cycle from the slide that covers it.",
                                "depth": "standard",
                                "audience": {
                                    "level": "beginner",
                                    "language": "en",
                                },
                                "constraints": [],
                                "style_contract": [],
                                "block_count": {"minimum": 3, "maximum": 5},
                                "plan_item": None,
                                "focus_blocks": [],
                                "source_policy": "grounded",
                            }
                        },
                    )
                ]
            )
        return ModelResponse(parts=[TextPart("Grounded in the slide you asked about.")])

    def composer_fn(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        from app.runs.executor import _current_user_prompt

        composer_payloads.append(ModelMessagesTypeAdapter.dump_json(messages).decode())
        seen_briefs.append(
            json.loads((_current_user_prompt(messages) or "{}").split("\n<learner_memory>", 1)[0])
        )
        return ModelResponse(
            parts=[
                ToolCallPart(
                    tool_name=info.output_tools[0].name,
                    tool_call_id="done",
                    args={
                        "schema_version": 1,
                        "claimed_status": "failed",
                        "claimed_block_ids": [],
                        "claimed_failures": [],
                        "addressed_objectives": ["Nothing: the pages did not support it."],
                    },
                )
            ]
        )

    services = AgentServices(
        canvas=LifecycleCanvasPatchService(factory),
        canvas_inspector=CanvasInspectorService(factory),
        illustrations=LifecycleIllustrationService(factory),
        memory=MemoryService(session_factory=factory, wake_channel=bus),
        coverage=CoverageService(session_factory=factory, wake_channel=bus),
        plans=PlanService(session_factory=factory, wake_channel=bus),
        sources=SourceService(session_factory=factory, storage=storage, grounding_token_budget=1),
    )
    deps = AppDeps(
        study=_snapshot(study_id, (await _owner(factory, study_id))),
        services=services,
        run_id=run_id,
        cancellation=CancellationToken(asyncio.Event(), asyncio.Event()),
        event_emitter=bus,
        composer_model=ModelBinding(model=FunctionModel(composer_fn), settings={"thinking": "low"}),
        planner_model=ModelBinding(model=FunctionModel(composer_fn), settings={"thinking": "xhigh"}),
        canvas=CanvasRunState(expected_canvas_version=0),
        tool_availability=ToolAvailability(topic_id=None, has_source=True),
    )

    await tutor_agent.run(
        "What does the deck say about the Calvin cycle?", deps=deps, model=FunctionModel(tutor_fn)
    )

    assert seen_briefs, "the Composer never received a brief"
    brief = seen_briefs[0]
    assert brief.get("required_pages") in (None, [], ()), (
        "the application spends required_pages; a leftover list is a pin the Composer never asked for"
    )
    grounding = brief["grounding"]
    assert [page["source_ref"]["page_number"] for page in grounding] == [3]
    assert "Calvin" in grounding[0]["content"], "the page's stored text, not the Tutor's transcription"
    assert brief["grounding_omitted_pages"] == 2, (
        "pinning the recovered page must not change which of the rest the budget still drops"
    )
    payload = composer_payloads[0]
    assert "Mention the fixing enzyme." not in payload, (
        "speaker notes ride the raw read_source_pages return; grounding content is page text only"
    )
    assert '"kind":"source_pages"' not in payload.replace(" ", "")


async def test_read_pages_names_requested_numbers_that_are_missing(
    db_session: AsyncSession, tmp_path
) -> None:
    factory = _factory(db_session)
    storage = AssetStorage(str(tmp_path))
    bus = InMemoryStudyEventBus()
    study_id, source_id, _run = await _ready_study(factory, storage, bus)
    service = SourceService(session_factory=factory, storage=storage, grounding_token_budget=12_000)

    result = await service.read_pages(
        study_id=study_id,
        user_id=await _owner(factory, study_id),
        source_id=source_id,
        pages=(1, 99),
    )

    assert isinstance(result, SourceReadResult)
    assert [page.number for page in result.pages] == [1]
    assert result.missing_pages == (99,)


async def test_read_pages_does_not_label_the_unqueried_tail_as_missing(
    db_session: AsyncSession, tmp_path
) -> None:
    factory = _factory(db_session)
    storage = AssetStorage(str(tmp_path))
    bus = InMemoryStudyEventBus()
    study_id, source_id, _run = await _ready_study(factory, storage, bus)
    service = SourceService(session_factory=factory, storage=storage, grounding_token_budget=12_000)
    # Nine unique numbers, with an existing page in the unqueried tail. Labeling that tail
    # missing would be a lie: the service never asked Postgres for it.
    over_limit = (1, *range(90, 90 + READ_PAGES_LIMIT - 1), 2)
    assert len(over_limit) == READ_PAGES_LIMIT + 1

    result = await service.read_pages(
        study_id=study_id,
        user_id=await _owner(factory, study_id),
        source_id=source_id,
        pages=over_limit,
    )

    assert isinstance(result, SourceReadResult)
    assert [page.number for page in result.pages] == [1]
    assert result.missing_pages == tuple(range(90, 90 + READ_PAGES_LIMIT - 1))
    assert 2 not in result.missing_pages


async def test_the_tutor_snapshot_names_pages_the_grounding_pack_omitted(
    db_session: AsyncSession, tmp_path
) -> None:
    factory = _factory(db_session)
    storage = AssetStorage(str(tmp_path))
    bus = InMemoryStudyEventBus()
    _study_id, source_id, run_id = await _ready_study(factory, storage, bus)

    async with factory() as session:
        projection = await build_study_projection(
            session,
            run_id=run_id,
            system_prompt=TUTOR_SYSTEM_PROMPT,
            grounding_token_budget=1,
        )

    assert projection is not None
    assert projection.snapshot.grounding_omitted_pages == 2
    assert [(page.source_id, page.page_number) for page in projection.snapshot.grounding_omitted] == [
        (source_id, 2),
        (source_id, 3),
    ]
    payload = projection.snapshot.model_dump(mode="json")
    injected = next(
        part.content.split("<study_snapshot>\n", 1)[1].split("\n</study_snapshot>", 1)[0]
        for message in projection.message_history
        if isinstance(message, ModelRequest)
        for part in message.parts
        if (
            isinstance(part, UserPromptPart)
            and isinstance(part.content, str)
            and part.content.startswith("<study_context>")
        )
    )
    assert json.loads(injected) == payload
    assert payload["grounding_omitted_pages"] == 2
    assert "study_id" not in payload and "user_id" not in payload and "topic_id" not in payload
    assert [page["page_number"] for page in payload["grounding_omitted"]] == [2, 3]
