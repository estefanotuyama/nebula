from copy import deepcopy
from dataclasses import replace
from typing import Literal, cast
from uuid import NAMESPACE_URL, UUID, uuid5

from pydantic_ai import Agent, ModelRetry, RunContext
from pydantic_ai.tools import ToolDefinition
from pydantic_ai.toolsets import FilteredToolset, FunctionToolset

from app.agents.composer.agent import composer_agent
from app.agents.composer.schemas import (
    AudienceFrame,
    BlockReceipt,
    ComposeBrief,
    CompositionFailure,
    CompositionReport,
    GroundingPage,
    NewSegmentBrief,
    PatchConflict,
    PlanItemContext,
)
from app.agents.deps import (
    AppDeps,
    CanvasDigestEntry,
    CanvasDigestItem,
    CanvasSectionDigest,
    MemoryProjection,
)
from app.agents.planner.agent import planner_agent
from app.agents.planner.schemas import (
    PlanBrief,
    PlannerAudience,
    PlannerGroundingPage,
    PlannerSource,
)
from app.agents.prompting import escape_prompt_data, escape_prompt_text, prompt_json
from app.agents.tutor.prompts import TUTOR_SYSTEM_PROMPT
from app.agents.tutor.schemas import (
    AdoptPlanArgs,
    AttachSourceToTopicArgs,
    CanvasBlockView,
    CanvasInspection,
    CanvasInspectionError,
    CanvasRevisionPreview,
    CreateTopicArgs,
    DraftPlanArgs,
    InspectCanvasArgs,
    MarkCoverageArgs,
    PlanToolError,
    QuickBlock,
    ReadSourcePagesArgs,
    RememberNoteArgs,
    ResolveNoteArgs,
    ReviseCanvasArgs,
    RevisePlanArgs,
    StartLessonArgs,
    TutorMemoryMutationReceipt,
)
from app.canvas.models import CanvasBlock
from app.canvas.schemas import AppendOperation, PlanBlock, PlanBlockItem, ReplaceOperation, SourceRef
from app.canvas.service import QUICK_BLOCK_LIMIT, UnknownCanvasBlockError
from app.core.exceptions import (
    BadRequestError,
    CancellationRequestedError,
    ConflictError,
    NotFoundError,
    QuickBlockLimitError,
    StaleCanvasVersionError,
    rejected_items,
)
from app.memory.prompt import append_learner_memory, learner_memory_context
from app.memory.schemas import LearnerMemoryContext, LearnerNoteView, MemoryMutationReceipt
from app.memory.service import LANGUAGE_NOTE_KEY
from app.plans.schemas import (
    AdoptionReceipt,
    CoverageReceipt,
    LessonLaunch,
    MissingConsent,
    PlanDraftReceipt,
    TopicReceipt,
)
from app.sources.schemas import SourceAttachReceipt, SourceReadError, SourceReadResult
from app.studies.projection import CANVAS_COLLAPSE_THRESHOLD

ACCEPTANCE_NEXT_STEP: dict[MissingConsent, str] = {
    "no_learner_message": (
        "Nobody accepted: this turn carries no learner message. Offer the plan in your reply and "
        "adopt it when they answer."
    ),
    "unseen_proposal": (
        "This version was authored after the learner last spoke, so they have not read it. Tell them "
        "what it now says, then adopt once they answer."
    ),
    "refused": (
        "The learner's reply refuses. Treat it as feedback: pass it to revise_plan, or ask them to "
        "confirm plainly, and adopt on that answer."
    ),
}

# Stale canvas versions become ModelRetry before this model-facing recovery map.
PATCH_CONFLICT_NEXT_STEP: dict[str, str] = {
    QuickBlockLimitError.code: (
        f"This turn already committed its {QUICK_BLOCK_LIMIT} quick blocks. Another one is teaching, "
        "not punctuation: send it to compose_canvas as one brief."
    ),
}

OPENING_HEADING_CONSTRAINT = (
    "The canvas is empty: open the composition with a heading block that names the lesson as a "
    "whole, not just its first section."
)
TOPIC_TOOL_NAMES = frozenset({"mark_coverage", "start_lesson"})
SOURCE_TOOL_NAMES = frozenset({"read_source_pages", "attach_source_to_topic"})

tutor_toolset = FunctionToolset[AppDeps]()


async def _filter_tutor_tools(ctx: RunContext[AppDeps], tool: ToolDefinition) -> bool:
    if tool.name in TOPIC_TOOL_NAMES and not ctx.deps.tool_availability.has_topic:
        return False
    return tool.name not in SOURCE_TOOL_NAMES or ctx.deps.tool_availability.has_source


def _prepare_canvas_block_ids(ctx: RunContext[AppDeps], tool: ToolDefinition) -> ToolDefinition:
    digest = ctx.deps.study.canvas_digest
    if any(isinstance(entry, CanvasSectionDigest) for entry in digest):
        return tool
    if not digest and ctx.deps.study.canvas_version > 0:
        return tool

    ids = list(
        dict.fromkeys(
            [entry.id for entry in digest if isinstance(entry, CanvasDigestItem)]
            + [block.id for patch in ctx.deps.canvas.committed for block in patch.result.blocks]
            + ctx.deps.canvas.queued_illustration_ids
            + (
                sorted(ctx.deps.canvas.revision_preview_ids, key=str)
                if ctx.deps.canvas.revision_preview_version == ctx.deps.canvas.expected_canvas_version
                else []
            )
            + ([ctx.deps.study.pinned_block.id] if ctx.deps.study.pinned_block else [])
        )
    )
    if not ids or len(ids) > CANVAS_COLLAPSE_THRESHOLD:
        return tool

    schema = deepcopy(tool.parameters_json_schema)
    schema["properties"]["block_ids"]["items"]["enum"] = [str(block_id) for block_id in ids]
    return replace(tool, parameters_json_schema=schema)


tutor_agent = Agent[AppDeps, str](
    deps_type=AppDeps,
    name="tutor",
    system_prompt=TUTOR_SYSTEM_PROMPT,
    toolsets=[FilteredToolset(tutor_toolset, filter_func=_filter_tutor_tools)],
)


@tutor_toolset.tool(strict=True, sequential=True)
async def compose_canvas(
    ctx: RunContext[AppDeps],
    brief: NewSegmentBrief,
) -> CompositionReport:
    """Append one self-contained three-to-eight-block teaching segment through the Composer.

    Existing blocks cannot change here. The Composer reads its canvas neighborhood. The application
    supplies audience, current assignment, accepted plan limits, and policy-selected source pages;
    it reports grounding_unavailable if required pages are absent. Returns a receipts-derived report
    after accepted batches commit.
    """
    # An append has nothing in focus, and the field is required, so a model fills it by inventing a
    # block -- whose citations would then narrow the whole-deck grounding pack below.
    # The Composer never sees the snapshot, so the brief carries its audience frame. The frame is
    # taken from the live snapshot,
    # which remember_note updates this turn -- not from the Tutor's placeholder.
    plan_item, plan_constraints = _current_lesson_context(ctx)
    return await _compose(
        ctx,
        brief.model_copy(
            update={
                "focus_blocks": (),
                "audience": _audience_frame(ctx),
                "plan_item": plan_item,
                "plan_constraints": plan_constraints,
            }
        ),
        placement="append",
        scope=(),
    )


@tutor_toolset.tool(strict=True, sequential=True, prepare=_prepare_canvas_block_ids)
async def revise_canvas(
    ctx: RunContext[AppDeps],
    revision: ReviseCanvasArgs,
) -> CompositionReport | CanvasInspectionError | CanvasRevisionPreview:
    """Revise one to eight blocks in place; never append.

    An unpinned first call reads selected blocks and both-side neighbors (up to ten) without mutation.
    Retry with explicit preview ids to commit; neighbors change only if selected. A pin permits its
    one id directly. Unknown ids error; a partial report names unchanged ids.
    """
    objective = ctx.deps.current_learner_request
    if objective is None:
        objective = revision.fallback_task
    if objective is None:
        return CanvasInspectionError(
            code="missing_revision_task",
            message="A message-free revision needs a fallback_task before it can change the canvas.",
            detail=None,
        )
    pinned = ctx.deps.study.pinned_block
    if pinned is not None and revision.block_ids != (pinned.id,):
        return CanvasInspectionError(
            code="pinned_revision_scope",
            message="A pinned revision can replace only the pinned block.",
            detail={"block_ids": [str(block_id) for block_id in revision.block_ids]},
        )
    try:
        if pinned is None and (
            ctx.deps.canvas.revision_preview_version != ctx.deps.canvas.expected_canvas_version
            or not set(revision.block_ids).issubset(ctx.deps.canvas.revision_preview_ids)
        ):
            preview = await ctx.deps.services.canvas_inspector.revision_preview(
                study_id=ctx.deps.study.study_id,
                block_ids=revision.block_ids,
            )
            ctx.deps.canvas.revision_preview_ids = {block.id for block in preview}
            ctx.deps.canvas.revision_preview_version = ctx.deps.canvas.expected_canvas_version
            return CanvasRevisionPreview(
                requested_block_ids=revision.block_ids,
                blocks=_canvas_block_views(preview),
            )
        blocks = await ctx.deps.services.canvas_inspector.inspect(
            study_id=ctx.deps.study.study_id,
            block_ids=revision.block_ids,
        )
    except (ConflictError, NotFoundError) as exc:
        return _inspection_error(exc)
    if not blocks:
        return CanvasInspectionError(
            code="empty_revision_scope",
            message="revise_canvas requires at least one existing block id",
            detail=None,
        )
    focus_blocks = tuple(
        {
            "block_id": block.id,
            "type": block.type,
            "revision": block.revision,
            "semantic_label": block.semantic_label,
            "payload": block.payload,
            "source_refs": tuple(block.source_refs or ()),
        }
        for block in blocks
    )
    plan_item, plan_constraints = _current_lesson_context(ctx)
    brief = ComposeBrief.model_validate(
        {
            "schema_version": 1,
            "mode": "revise",
            "objective": objective,
            "depth": "standard",
            # Constraints and memory are commitments already made to the learner, so a rewrite
            # that arrives
            # without them is a rewrite licensed to undo them. Same live snapshot as compose_canvas.
            "audience": _audience_frame(ctx),
            "constraints": ("Preserve the requested block identities.",),
            "prior_context": revision.prior_context,
            "style_contract": (),
            # Every focus block is rewritten: the ids the Tutor passed are the revision. An envelope
            # narrower than the focus set would ask the Composer for a rewrite and then forbid it.
            "block_count": {"minimum": len(focus_blocks), "maximum": len(focus_blocks)},
            "plan_item": plan_item,
            "plan_constraints": plan_constraints,
            "focus_blocks": focus_blocks,
            "source_policy": revision.source_policy,
        }
    )
    return await _compose(
        ctx,
        brief,
        placement="revise",
        scope=tuple(block.id for block in blocks),
    )


async def _compose(
    ctx: RunContext[AppDeps],
    brief: ComposeBrief,
    *,
    placement: Literal["append", "revise"],
    scope: tuple[UUID, ...],
) -> CompositionReport:
    if placement == "append":
        # Only an append can obey the naming rule: a revision replaces its focus blocks and nothing
        # else, so on that placement the constraint orders the one operation apply_canvas_patch's
        # gate rejects -- and the contract-legal reading left is rewriting the very block the
        # learner asked to fix into a heading.
        brief = _name_an_empty_canvas(ctx, brief)
    grounded = await _ground_compose_brief(ctx, brief)
    if isinstance(grounded, CompositionFailure):
        return CompositionReport(
            status="failed",
            block_ids=(),
            canvas_version=ctx.deps.canvas.expected_canvas_version,
            failures=(grounded,),
            claimed_objectives=(),
        )
    brief = grounded
    committed_cursor = len(ctx.deps.canvas.committed)
    illustration_cursor = len(ctx.deps.canvas.queued_illustration_ids)
    failure_cursor = len(ctx.deps.canvas.failures)
    composer_deps = replace(
        ctx.deps,
        composition_placement=placement,
        composition_scope=scope,
        composition_citable_pages=frozenset(
            (page.source_ref.source_id, page.source_ref.page_number) for page in brief.grounding
        ),
    )
    result = await composer_agent.run(
        append_learner_memory(
            prompt_json(brief),
            _learner_memory_context(ctx),
        ),
        conversation_id=str(ctx.deps.study.study_id),
        deps=composer_deps,
        model=ctx.deps.composer_model.model,
        model_settings=ctx.deps.composer_model.settings,
        usage=ctx.usage,
        usage_limits=ctx.usage_limits,
    )
    committed = tuple(
        patch for patch in ctx.deps.canvas.committed[committed_cursor:] if patch.origin == "composer"
    )
    failures = tuple(
        CompositionFailure(
            code=failure.code,
            message=failure.message,
            detail=failure.detail,
        )
        for failure in ctx.deps.canvas.failures[failure_cursor:]
        if failure.origin == "composer"
    )
    # queue_illustration writes without apply_patch, so those ids are not in `committed`.
    # They count toward the envelope even while the drawings are still pending.
    illustration_ids = tuple(ctx.deps.canvas.queued_illustration_ids[illustration_cursor:])
    block_ids = tuple(block.id for patch in committed for block in patch.result.blocks) + illustration_ids
    canvas_version = ctx.deps.canvas.expected_canvas_version
    if committed or illustration_ids:
        # "completed" would otherwise mean "at least one patch landed", so a revision that rewrote
        # three of six blocks and stopped would report success for a lesson still half in its old voice.
        committed_ids = set(block_ids)
        unrevised = tuple(str(block_id) for block_id in scope if block_id not in committed_ids)
        if unrevised:
            failures = (
                *failures,
                CompositionFailure(
                    code="incomplete_revision",
                    message=(
                        "The revision did not rewrite every requested block: the ids in detail still "
                        "hold their old text. Send those ids back through revise_canvas, or tell the "
                        "learner which parts still read the old way."
                    ),
                    detail={"block_ids": list(unrevised)},
                ),
            )
        # The same lie on append: no patch failures plus two committed blocks is not the
        # three-to-eight envelope the brief asked for, and the Tutor is told completed means
        # the whole segment is present.
        if placement == "append" and len(block_ids) < brief.block_count.minimum:
            failures = (
                *failures,
                CompositionFailure(
                    code="incomplete_segment",
                    message=(
                        "The composition did not land the whole segment: the brief asked for at least "
                        f"{brief.block_count.minimum} blocks and {len(block_ids)} reached the canvas. "
                        "Send what is still missing through compose_canvas, or tell the learner which "
                        "parts are not there."
                    ),
                    detail={
                        "committed": len(block_ids),
                        "minimum": brief.block_count.minimum,
                    },
                ),
            )
        status: Literal["completed", "partial", "failed"] = "partial" if failures else "completed"
    else:
        status = "failed"
        if not failures:
            failures = (
                CompositionFailure(
                    code="no_committed_patches",
                    message=(
                        "The Composer finished without committing a canvas patch, so nothing from "
                        "this brief reached the canvas. Do not hand off a segment that is not there: "
                        "send one narrower brief, or answer the learner in chat instead."
                    ),
                    detail=None,
                ),
            )
    return CompositionReport(
        status=status,
        block_ids=block_ids,
        pending_illustration_ids=illustration_ids,
        pending_illustration_view=(
            None
            if not illustration_ids
            else "blank_placeholder"
            if placement == "append"
            else "previous_drawing"
        ),
        canvas_version=canvas_version,
        failures=failures,
        claimed_objectives=result.output.addressed_objectives,
    )


@tutor_toolset.tool(strict=True, sequential=True)
async def quick_block(
    ctx: RunContext[AppDeps],
    block: QuickBlock,
) -> BlockReceipt | PatchConflict:
    """Commit one whitelisted block straight to the canvas, without a Composer.

    Pass a complete block with source references when applicable. Do not use it for a lesson, a
    walkthrough, a practice sequence, or any point that needs a second block to land -- the whitelist
    is narrow on purpose and a turn's quick blocks are capped. Returns its committed id, revision, and
    canvas version, or a non-retryable state error. A successful return is already visible.
    """
    try:
        result = await ctx.deps.commit_patch(
            (AppendOperation(blocks=(block,)),),
            origin="tutor_quick",
            tool_call_id=ctx.tool_call_id,
        )
    except CancellationRequestedError:
        raise
    except BadRequestError as exc:
        # A retry is not an outcome; see apply_canvas_patch's handler.
        raise ModelRetry(
            f"Canvas validation rejected the quick block: {exc.message}{rejected_items(exc)}"
        ) from exc
    except StaleCanvasVersionError as exc:
        raise ModelRetry(exc.message) from exc
    except (ConflictError, NotFoundError) as exc:
        ctx.deps.record_failure(
            origin="tutor_quick",
            code=exc.code,
            message=exc.message,
            detail=exc.detail,
        )
        return PatchConflict(
            code=exc.code,
            message=PATCH_CONFLICT_NEXT_STEP.get(exc.code, exc.message),
            detail=exc.detail,
        )
    committed = result.blocks[0]
    return BlockReceipt(
        command_id=result.command_id,
        block_id=committed.id,
        revision=committed.revision,
        canvas_version=result.canvas_version,
        event_seq=result.event_seq,
        warnings=(),
    )


@tutor_toolset.tool(strict=True, prepare=_prepare_canvas_block_ids)
async def inspect_canvas(
    ctx: RunContext[AppDeps],
    request: InspectCanvasArgs,
) -> CanvasInspection | CanvasInspectionError:
    """Read full payloads for up to ten current Study blocks.

    Pass exact current ids; unknown or foreign ids return an error. Results follow canvas order.
    """
    try:
        blocks = await ctx.deps.services.canvas_inspector.inspect(
            study_id=ctx.deps.study.study_id,
            block_ids=request.block_ids,
        )
    except (ConflictError, NotFoundError) as exc:
        return _inspection_error(exc)
    return CanvasInspection(blocks=_canvas_block_views(blocks))


def _canvas_block_views(blocks: tuple[CanvasBlock, ...]) -> tuple[CanvasBlockView, ...]:
    return tuple(
        CanvasBlockView(
            id=block.id,
            position=block.position,
            type=block.type,
            revision=block.revision,
            status=block.status,
            semantic_label=escape_prompt_text(block.semantic_label),
            payload=cast(dict[str, object], escape_prompt_data(block.payload)),
            source_refs=cast(
                tuple[dict[str, object], ...],
                escape_prompt_data(tuple(block.source_refs or ())),
            ),
        )
        for block in blocks
    )


@tutor_toolset.tool(strict=True, sequential=True)
async def remember_note(
    ctx: RunContext[AppDeps],
    note: RememberNoteArgs,
) -> TutorMemoryMutationReceipt | CanvasInspectionError:
    """Upsert one durable learner-memory observation.

    The note's identity is scope, concept_key and kind together: repeating all three rewrites that note,
    while a drifting concept_key writes a duplicate instead. Write concept_key as an English snake_case
    identifier even when the Study is in another language, and reuse a key already in play -- the
    current assignment's item_key, or an injected note's concept_key -- whenever the note is about that
    same thing, because memory relevance is ranked by matching them. One key is reserved: scope user,
    kind preference, concept_key "language", whose observation names the language the learner writes in
    and its variety, such as "Brazilian Portuguese (pt-BR)". That note is the only record of it, and
    every plan, lesson and summary authored for this learner is written in what it says, including a
    composition or plan drafted later this turn. Pass the observation and whether the learner stated
    it or it was inferred. Returns a safe per-run U/T reference and concept key after the visible
    update commits.
    """
    try:
        receipt = await ctx.deps.services.memory.remember_note(
            study_id=ctx.deps.study.study_id,
            user_id=ctx.deps.study.user_id,
            run_id=ctx.deps.run_id,
            scope=note.scope,
            kind=note.kind,
            concept_key=note.concept_key,
            observation=note.observation,
            basis=note.basis,
        )
    except (ConflictError, NotFoundError) as exc:
        return _inspection_error(exc)
    safe_receipt = _tutor_memory_receipt(ctx, receipt)
    await _refresh_projected_memory(ctx)
    return safe_receipt


@tutor_toolset.tool(strict=True, sequential=True)
async def resolve_note(
    ctx: RunContext[AppDeps],
    resolution: ResolveNoteArgs,
) -> TutorMemoryMutationReceipt | CanvasInspectionError:
    """Resolve one learner-memory note without deleting its evidence.

    Pass the U/T reference from injected memory or a memory receipt in this run, plus a concise
    resolution reason. References are per-run: U means global learner memory and T means current-topic
    memory. Returns the same safe reference after the visible update commits, or a non-retryable state
    error.
    """
    note_id = ctx.deps.study.memory_note_refs.get(resolution.note_ref)
    if note_id is None:
        return CanvasInspectionError(
            code="memory_ref_not_found",
            message="learner-memory reference is not available in this run",
            detail={"note_ref": resolution.note_ref},
        )
    try:
        receipt = await ctx.deps.services.memory.resolve_note(
            study_id=ctx.deps.study.study_id,
            user_id=ctx.deps.study.user_id,
            run_id=ctx.deps.run_id,
            note_id=note_id,
            reason=resolution.reason,
        )
    except NotFoundError:
        return CanvasInspectionError(
            code="memory_ref_not_found",
            message="learner-memory reference is no longer available",
            detail={"note_ref": resolution.note_ref},
        )
    except ConflictError as exc:
        return _inspection_error(exc)
    safe_receipt = _tutor_memory_receipt(ctx, receipt)
    await _refresh_projected_memory(ctx)
    return safe_receipt


@tutor_toolset.tool(strict=True, sequential=True)
async def mark_coverage(
    ctx: RunContext[AppDeps],
    coverage: MarkCoverageArgs,
) -> CoverageReceipt | CanvasInspectionError:
    """Record the current study's coverage state for one existing plan item.

    Call it once this study has taught the item's objective: covered means taught, never mastery proven.
    A wrong quiz answer is a memory note, not a coverage change, and adopting a plan or starting its
    lesson already set in_progress. Pass an existing plan item id, its state, and concise evidence.
    Returns the committed coverage receipt or a non-retryable state error; covered records cite this
    study as their evidence source.
    """
    try:
        return await ctx.deps.services.coverage.mark_coverage(
            study_id=ctx.deps.study.study_id,
            user_id=ctx.deps.study.user_id,
            run_id=ctx.deps.run_id,
            plan_item_id=coverage.plan_item_id,
            state=coverage.state,
            evidence=coverage.evidence,
        )
    except (ConflictError, NotFoundError) as exc:
        return _inspection_error(exc)


def _inspection_error(exc: ConflictError | NotFoundError) -> CanvasInspectionError:
    if isinstance(exc, UnknownCanvasBlockError):
        return CanvasInspectionError(
            code=exc.code,
            message=(
                "Do not reuse the rejected id. Make a new call only with an exact current block id "
                "already available to you, or ask the learner to pin the block."
            ),
            detail=exc.detail,
        )
    return CanvasInspectionError(code=exc.code, message=exc.message, detail=exc.detail)


def _audience_frame(ctx: RunContext[AppDeps]) -> AudienceFrame:
    # level stays "mixed" because nothing records one: the snapshot carries no learner level, and a
    # guess here would reach the Composer as a commitment the learner never made.
    return AudienceFrame(
        level="mixed",
        language=ctx.deps.study.language,
    )


def _learner_memory_context(ctx: RunContext[AppDeps]) -> LearnerMemoryContext:
    return learner_memory_context(ctx.deps.study.user_memory, ctx.deps.study.topic_memory)


def _tutor_memory_receipt(
    ctx: RunContext[AppDeps],
    receipt: MemoryMutationReceipt,
) -> TutorMemoryMutationReceipt:
    note_ref = _memory_reference(ctx, receipt.note)
    return TutorMemoryMutationReceipt(
        action=receipt.action,
        note_ref=note_ref,
        concept_key=receipt.note.concept_key,
    )


def _memory_reference(ctx: RunContext[AppDeps], note: LearnerNoteView) -> str:
    for reference, note_id in ctx.deps.study.memory_note_refs.items():
        if note_id == note.id:
            return reference
    prefix = "U" if note.scope == "user" else "T"
    indices = tuple(
        int(reference[1:]) for reference in ctx.deps.study.memory_note_refs if reference.startswith(prefix)
    )
    reference = f"{prefix}{max(indices, default=0) + 1}"
    ctx.deps.study.memory_note_refs[reference] = note.id
    return reference


async def _refresh_projected_memory(ctx: RunContext[AppDeps]) -> None:
    # A memory mutation commits before this read. Re-selecting with the startup projection's
    # ranking and caps lets later specialists see the committed state, while existing per-run
    # U/T references (including a just-issued receipt) never change identity.
    user_notes, topic_notes, language = await ctx.deps.services.memory.projected_notes(
        study_id=ctx.deps.study.study_id, user_id=ctx.deps.study.user_id
    )
    for note in (*user_notes, *topic_notes):
        is_language = (
            note.scope == "user"
            and note.kind == "preference"
            and note.concept_key.casefold() == LANGUAGE_NOTE_KEY
        )
        if not is_language:
            _memory_reference(ctx, note)
    ctx.deps.study.user_memory = tuple(_memory_projection(note) for note in user_notes)
    ctx.deps.study.topic_memory = tuple(_memory_projection(note) for note in topic_notes)
    ctx.deps.study.language = language


def _memory_projection(note: LearnerNoteView) -> MemoryProjection:
    return MemoryProjection(
        id=note.id,
        concept_key=note.concept_key,
        kind=note.kind,
        observation=note.observation,
        basis=note.basis,
        status=note.status,
    )


@tutor_toolset.tool(strict=True, sequential=True)
async def draft_plan(
    ctx: RunContext[AppDeps],
    request: DraftPlanArgs,
) -> PlanDraftReceipt | PlanToolError:
    """Draft one visible learning plan from the learner's confirmed goal.

    Use after gathering meaningful scope constraints. Pass the goal, only constraints that affect its
    sequence or scope, and the ready source ids selected for this route. The new draft returns its
    committed version and canvas block after validation.
    """
    brief = _plan_brief(
        ctx,
        goal=request.goal,
        constraints=request.constraints,
        source_ids=request.source_ids,
    )
    if isinstance(brief, PlanToolError):
        return brief
    brief = await _attach_planner_grounding(ctx, brief)
    try:
        plan_id = await ctx.deps.services.plans.create_draft(
            study_id=ctx.deps.study.study_id,
            user_id=ctx.deps.study.user_id,
        )
        placeholder = PlanBlock(
            plan_id=plan_id,
            status="drafting",
            title="Drafting plan",
            items=(
                PlanBlockItem(
                    item_key="drafting",
                    title="Drafting the learning path",
                    objective="Turning the confirmed goal into a prerequisite-aware sequence.",
                ),
            ),
        )
        projected = await ctx.deps.commit_patch(
            (AppendOperation(blocks=(placeholder,)),),
            origin="plan_projection",
            tool_call_id=f"{ctx.tool_call_id}:drafting",
        )
        placeholder_block = projected.blocks[0]
        await ctx.deps.services.plans.attach_canvas_block(
            study_id=ctx.deps.study.study_id,
            user_id=ctx.deps.study.user_id,
            plan_id=plan_id,
            canvas_block_id=placeholder_block.id,
        )
        draft = await _run_planner(ctx, brief)
        stored = await ctx.deps.services.plans.store_draft(
            study_id=ctx.deps.study.study_id,
            user_id=ctx.deps.study.user_id,
            plan_id=plan_id,
            expected_version=0,
            goal=request.goal,
            draft=draft,
            source_ids=request.source_ids,
            constraints=request.constraints,
        )
        block = await ctx.deps.services.plans.plan_block(
            plan_id=plan_id,
            version=stored.version,
            snapshot=stored.snapshot,
            changes=stored.changes,
        )
        committed = await ctx.deps.commit_patch(
            (
                ReplaceOperation(
                    block_id=placeholder_block.id,
                    expected_revision=placeholder_block.revision,
                    block=block,
                ),
            ),
            origin="plan_projection",
            tool_call_id=f"{ctx.tool_call_id}:validated",
        )
        return PlanDraftReceipt(
            plan_id=plan_id,
            version=stored.version,
            canvas_block_id=placeholder_block.id,
            canvas_version=committed.canvas_version,
            event_seq=committed.event_seq,
        )
    except CancellationRequestedError:
        raise
    except (ConflictError, NotFoundError) as exc:
        return _plan_error(exc)


@tutor_toolset.tool(strict=True, sequential=True)
async def revise_plan(
    ctx: RunContext[AppDeps],
    request: RevisePlanArgs,
) -> PlanDraftReceipt | PlanToolError:
    """Revise one visible plan while preserving stable item identities.

    Use only after learner feedback changes the draft. Pass the last returned version and concise
    feedback. Stored constraints from the original draft travel with the revision. A stale version
    returns a state error; success replaces the same canvas block.
    """
    try:
        reference, current = await ctx.deps.services.plans.latest_draft(
            study_id=ctx.deps.study.study_id,
            user_id=ctx.deps.study.user_id,
            plan_id=request.plan_id,
        )
        if reference.latest_version != request.expected_version:
            return PlanToolError(
                code="conflict",
                message="expected_version is stale",
                detail={"expected": request.expected_version, "actual": reference.latest_version},
            )
        current_block = (
            await ctx.deps.services.canvas_inspector.inspect(
                study_id=ctx.deps.study.study_id,
                block_ids=(reference.canvas_block_id,),
            )
        )[0]
        brief = _plan_brief(
            ctx,
            goal=current.goal,
            constraints=current.constraints,
            source_ids=current.source_ids,
            current_plan=current.as_draft(),
            feedback=request.feedback,
        )
        if isinstance(brief, PlanToolError):
            return brief
        brief = await _attach_planner_grounding(ctx, brief)
        draft = await _run_planner(ctx, brief)
        stored = await ctx.deps.services.plans.store_draft(
            study_id=ctx.deps.study.study_id,
            user_id=ctx.deps.study.user_id,
            plan_id=request.plan_id,
            expected_version=request.expected_version,
            goal=current.goal,
            draft=draft,
            source_ids=current.source_ids,
            constraints=current.constraints,
        )
        block = await ctx.deps.services.plans.plan_block(
            plan_id=request.plan_id,
            version=stored.version,
            snapshot=stored.snapshot,
            changes=stored.changes,
        )
        committed = await ctx.deps.commit_patch(
            (
                ReplaceOperation(
                    block_id=current_block.id,
                    expected_revision=current_block.revision,
                    block=block,
                ),
            ),
            origin="plan_projection",
            tool_call_id=f"{ctx.tool_call_id}:revision",
        )
        return PlanDraftReceipt(
            plan_id=request.plan_id,
            version=stored.version,
            canvas_block_id=current_block.id,
            canvas_version=committed.canvas_version,
            event_seq=committed.event_seq,
        )
    except (ConflictError, NotFoundError) as exc:
        return _plan_error(exc)


@tutor_toolset.tool(strict=True, sequential=True)
async def create_topic(
    ctx: RunContext[AppDeps],
    request: CreateTopicArgs,
) -> TopicReceipt | PlanToolError:
    """Create one empty Topic after the learner explicitly asks for a container.

    Pass the learner-visible name and goal. Use only for a deliberate zero-plan Topic; the committed
    receipt makes the Topic available to state-aware tools.
    """
    if (
        await ctx.deps.services.plans.missing_topic_intent(
            study_id=ctx.deps.study.study_id,
            run_id=ctx.deps.run_id,
        )
        is not None
    ):
        return PlanToolError(
            code="topic_intent_required",
            message=(
                "Nothing in this turn asks for a Topic. Offer one in your reply and create it when "
                "the learner answers."
            ),
            detail=None,
        )
    try:
        receipt = await ctx.deps.services.plans.create_topic(
            study_id=ctx.deps.study.study_id,
            user_id=ctx.deps.study.user_id,
            request=request.topic,
        )
    except (ConflictError, NotFoundError) as exc:
        return _plan_error(exc)
    ctx.deps.tool_availability.topic_id = receipt.topic_id
    return receipt


@tutor_toolset.tool(strict=True, sequential=True)
async def adopt_plan(
    ctx: RunContext[AppDeps],
    request: AdoptPlanArgs,
) -> AdoptionReceipt | PlanToolError:
    """Adopt one explicitly accepted plan into a Topic without starting a lesson.

    Use only when the learner accepted the current plan in this turn. Pass its current version, choose an
    existing Topic or optional new Topic details, and map this Study only when a matching item is known.
    A version authored after the learner last spoke is refused: propose it, and adopt on their reply.
    """
    missing = await ctx.deps.services.plans.missing_acceptance(
        study_id=ctx.deps.study.study_id,
        run_id=ctx.deps.run_id,
        plan_id=request.plan_id,
        version=request.expected_version,
    )
    if missing is not None:
        return PlanToolError(
            code="acceptance_required",
            message=ACCEPTANCE_NEXT_STEP[missing],
            detail=None,
        )
    try:
        receipt = await ctx.deps.services.plans.adopt(
            study_id=ctx.deps.study.study_id,
            user_id=ctx.deps.study.user_id,
            plan_id=request.plan_id,
            version=request.expected_version,
            topic_id=request.topic_id,
            new_topic=request.new_topic,
            plan_item_id=request.current_study_item_id,
        )
    except (ConflictError, NotFoundError) as exc:
        return _plan_error(exc)
    ctx.deps.tool_availability.topic_id = receipt.topic_id
    return receipt


@tutor_toolset.tool(strict=True, sequential=True)
async def start_lesson(
    ctx: RunContext[AppDeps],
    request: StartLessonArgs,
) -> LessonLaunch | PlanToolError:
    """Launch the next or requested plan item in a fresh Study.

    Use for a Topic only. Do not use it if this Study already is that lesson. Pass a plan item id when
    the learner chose one; otherwise the service resolves the next uncovered item. The return contains
    the new Study route; this Study's own lesson returns this route and does not mint.
    """
    # The same Topic the filter used to offer this tool. The projection snapshot is bound once per run
    # and cannot see an adoption from earlier in this turn, which is the one turn that reaches here.
    topic_id = ctx.deps.tool_availability.topic_id
    if topic_id is None:
        return PlanToolError(code="topic_required", message="start_lesson requires a Topic", detail=None)
    client_request_id = uuid5(
        NAMESPACE_URL,
        f"nebula:lesson:{ctx.deps.run_id}:{ctx.tool_call_id or 'start'}",
    )
    try:
        launch = await ctx.deps.services.plans.start_lesson(
            user_id=ctx.deps.study.user_id,
            topic_id=topic_id,
            plan_item_id=request.plan_item_id,
            client_request_id=client_request_id,
            study_id=ctx.deps.study.study_id,
        )
    except (ConflictError, NotFoundError) as exc:
        return _plan_error(exc)
    # Follow-up runs auto-compose. This Study already being the lesson is not a launch.
    if launch.study_id != ctx.deps.study.study_id:
        ctx.deps.launched_run_ids.append(launch.run_id)
    return launch


@tutor_toolset.tool(strict=True, sequential=True)
async def read_source_pages(
    ctx: RunContext[AppDeps],
    request: ReadSourcePagesArgs,
) -> SourceReadResult | SourceReadError:
    """Read the full text and notes of up to eight pages from an attached, ready source.

    Use when the whole-deck grounding pack is not enough and specific pages must be consulted. Pass the
    source id and the exact page numbers. Returns those pages, names any requested numbers that were
    not found, or a non-retryable state error.
    """
    result = await ctx.deps.services.sources.read_pages(
        study_id=ctx.deps.study.study_id,
        user_id=ctx.deps.study.user_id,
        source_id=request.source_id,
        pages=request.pages,
    )
    if isinstance(result, SourceReadResult):
        ctx.deps.pages_read_this_turn.update((result.source_id, page.number) for page in result.pages)
        return result.model_copy(
            update={
                "filename": escape_prompt_text(result.filename),
                "pages": tuple(
                    page.model_copy(
                        update={
                            "title": (escape_prompt_text(page.title) if page.title is not None else None),
                            "text": escape_prompt_text(page.text),
                            "notes": (escape_prompt_text(page.notes) if page.notes is not None else None),
                        }
                    )
                    for page in result.pages
                ),
            }
        )
    return result


@tutor_toolset.tool(strict=True, sequential=True)
async def attach_source_to_topic(
    ctx: RunContext[AppDeps],
    request: AttachSourceToTopicArgs,
) -> SourceAttachReceipt | SourceReadError:
    """Move one study-attached source up to its Topic after the learner asks to reuse it there.

    Use only for a study inside a Topic and only on explicit intent. Passes the source id; the source then
    grounds every study in the Topic. Returns the attachment receipt or a non-retryable state error.
    """
    return await ctx.deps.services.sources.attach_to_topic(
        study_id=ctx.deps.study.study_id,
        user_id=ctx.deps.study.user_id,
        source_id=request.source_id,
    )


def _plan_error(exc: ConflictError | NotFoundError) -> PlanToolError:
    return PlanToolError(code=exc.code, message=exc.message, detail=exc.detail)


def _name_an_empty_canvas(ctx: RunContext[AppDeps], brief: ComposeBrief) -> ComposeBrief:
    # The study takes its name from the first heading committed to it, so a canvas that has none yet
    # needs the composition to carry one. The test is the application's: neither mode nor placement
    # distinguishes a first composition from a later append, and a rule applied to every append would
    # stamp a fresh title into the middle of the document.
    #
    # It asks whether a heading exists rather than whether the canvas is empty, because quick_block
    # can commit first and cannot emit a heading -- an emptiness test would leave every study that
    # opened with one nameless forever. The digest already carries block types, so this costs no query.
    # Residual: two compositions in one run share a snapshot, so the second still sees no heading and
    # may add a second one. That is cosmetic and self-correcting; a permanently unnamed study is not.
    if _canvas_has_heading(ctx.deps.study.canvas_digest):
        return brief
    return brief.model_copy(update={"constraints": (*brief.constraints, OPENING_HEADING_CONSTRAINT)})


def _canvas_has_heading(digest: tuple[CanvasDigestEntry, ...]) -> bool:
    return any(
        entry.type == "heading" if entry.kind == "block" else "heading" in entry.block_types
        for entry in digest
    )


def _assignment_page_refs(ctx: RunContext[AppDeps]) -> frozenset[tuple[UUID, int]]:
    topic = ctx.deps.study.topic
    if topic is None or topic.current_assignment is None:
        return frozenset()
    return frozenset(
        (page_range.source_id, number)
        for page_range in topic.current_assignment.page_ranges
        for number in range(page_range.start_page, page_range.end_page + 1)
    )


def _current_lesson_context(
    ctx: RunContext[AppDeps],
) -> tuple[PlanItemContext | None, tuple[str, ...]]:
    topic = ctx.deps.study.topic
    assignment = None if topic is None else topic.current_assignment
    if assignment is None:
        return None, ()
    plan_item = PlanItemContext(
        item_key=assignment.item_key,
        title=assignment.title,
        objective=assignment.objective,
    )
    plan_constraints = () if topic is None or topic.plan is None else topic.plan.constraints
    return plan_item, plan_constraints


async def _ground_compose_brief(
    ctx: RunContext[AppDeps], brief: ComposeBrief
) -> ComposeBrief | CompositionFailure:
    # Models propose the source policy; the application supplies every page's text. Pages this
    # turn's read_source_pages already recovered are pinned the same way a
    # Tutor-named required_page is, so a recovery the pack omitted does not depend on copying those
    # numbers into the brief. required_pages is spent here and never reaches the Composer.
    if brief.source_policy == "general_knowledge" or not ctx.deps.tool_availability.has_source:
        return _ungrounded(brief)
    # A revision is grounded so the Composer can read the pages behind the citations it is being
    # asked to carry over. Narrow the pack to those sources and pin those pages the same way a
    # Tutor-read required_page is pinned: the budget truncates on overflow, and crowding the cited
    # page out -- by another deck or by earlier pages of the same deck -- is the one thing this
    # grounding exists to prevent.
    cited_pages = frozenset(
        (ref.source_id, ref.page_number) for block in brief.focus_blocks for ref in block.source_refs
    )
    # Compose on a plan-item Study: the assignment's page_ranges are the pack, not a pin in front of
    # the truncated whole-deck prefix. Empty ranges (planner rule 19) keep the whole-deck pack.
    assignment_pages = _assignment_page_refs(ctx) if brief.mode == "compose" else frozenset()
    pack = await ctx.deps.services.sources.grounding_pack(
        study_id=ctx.deps.study.study_id,
        source_ids=tuple({source_id for source_id, _ in cited_pages}) or None,
        required_pages=cited_pages
        | frozenset((ref.source_id, ref.page_number) for ref in brief.required_pages)
        | assignment_pages
        | frozenset(ctx.deps.pages_read_this_turn),
        required_only=bool(assignment_pages),
    )
    if not pack.pages:
        return _ungrounded(brief)
    grounding = tuple(
        GroundingPage(
            source_ref=SourceRef(source_id=slice_.source_id, page_number=slice_.page_number),
            title=slice_.title,
            content=slice_.content,
        )
        for slice_ in pack.pages
    )
    return brief.model_copy(
        update={
            "required_pages": (),
            "grounding": grounding,
            "grounding_omitted_pages": pack.omitted_pages,
        }
    )


def _ungrounded(brief: ComposeBrief) -> ComposeBrief | CompositionFailure:
    # A policy and the grounding behind it cannot disagree. grounded and strict_sources both name
    # pages the Composer must have; with none, rewriting the label and teaching from general
    # knowledge is a successful lesson the Tutor then announces as using the deck. Fail with the
    # cause so the Tutor can tell the learner, or compose under general_knowledge on purpose.
    if brief.source_policy != "general_knowledge":
        return CompositionFailure(
            code="grounding_unavailable",
            message=(
                "No source pages are available to this Study, so a "
                f"{brief.source_policy} segment has nothing to author from. Tell the learner "
                "the deck is not readable yet, or compose under general_knowledge."
            ),
            detail=None,
        )
    return brief.model_copy(
        update={
            "source_policy": "general_knowledge",
            "required_pages": (),
            "grounding": (),
            "grounding_omitted_pages": 0,
        }
    )


async def _attach_planner_grounding(ctx: RunContext[AppDeps], brief: PlanBrief) -> PlanBrief:
    source_ids = tuple(source.id for source in brief.source_manifest)
    if not source_ids:
        return brief
    pack = await ctx.deps.services.sources.grounding_pack(
        study_id=ctx.deps.study.study_id,
        source_ids=source_ids,
    )
    if not pack.pages:
        return brief
    grounding = tuple(
        PlannerGroundingPage(
            source_id=slice_.source_id,
            page_number=slice_.page_number,
            title=slice_.title,
            content=slice_.content,
        )
        for slice_ in pack.pages
    )
    return brief.model_copy(update={"grounding": grounding, "grounding_omitted_pages": pack.omitted_pages})


async def _run_planner(ctx: RunContext[AppDeps], brief: PlanBrief):
    result = await planner_agent.run(
        append_learner_memory(
            prompt_json(brief),
            _learner_memory_context(ctx),
        ),
        conversation_id=str(ctx.deps.study.study_id),
        model=ctx.deps.planner_model.model,
        model_settings=ctx.deps.planner_model.settings,
        usage=ctx.usage,
        usage_limits=ctx.usage_limits,
    )
    return result.output


def _plan_brief(
    ctx: RunContext[AppDeps],
    *,
    goal: str,
    constraints: tuple[str, ...],
    source_ids: tuple[UUID, ...],
    current_plan=None,
    feedback: str | None = None,
) -> PlanBrief | PlanToolError:
    sources_by_id = {source.id: source for source in ctx.deps.study.source_manifest}
    missing_source_ids = tuple(source_id for source_id in source_ids if source_id not in sources_by_id)
    unavailable_source_ids = tuple(
        source_id
        for source_id in source_ids
        if source_id in sources_by_id and sources_by_id[source_id].status != "ready"
    )
    if missing_source_ids or unavailable_source_ids:
        return PlanToolError(
            code="source_not_available",
            message="draft_plan requires selected sources that are ready and available to this Study",
            detail={
                "missing_source_ids": [str(source_id) for source_id in missing_source_ids],
                "unavailable_source_ids": [str(source_id) for source_id in unavailable_source_ids],
            },
        )
    return PlanBrief(
        goal=goal,
        audience=PlannerAudience(
            level="mixed",
            language=ctx.deps.study.language,
        ),
        constraints=constraints,
        source_manifest=tuple(
            PlannerSource(id=source.id, filename=source.filename, page_count=source.page_count)
            for source_id in source_ids
            if (source := sources_by_id[source_id]).status == "ready"
        ),
        current_plan=current_plan,
        feedback=feedback,
    )
