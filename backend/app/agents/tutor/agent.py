from dataclasses import replace
from typing import Literal
from uuid import UUID

import logfire
from pydantic_ai import Agent, ModelRetry, RunContext
from pydantic_ai.tools import ToolDefinition
from pydantic_ai.toolsets import FilteredToolset, FunctionToolset

from app.agents.composer.agent import composer_agent
from app.agents.composer.schemas import (
    BlockReceipt,
    ComposeBrief,
    CompositionFailure,
    CompositionReport,
    PatchConflict,
)
from app.agents.deps import AppDeps
from app.agents.tutor.prompts import TUTOR_SYSTEM_PROMPT
from app.agents.tutor.schemas import (
    CanvasBlockView,
    CanvasInspection,
    CanvasInspectionError,
    InspectCanvasArgs,
    MarkCoverageArgs,
    QuickBlock,
    RememberNoteArgs,
    ResolveNoteArgs,
    ReviseCanvasArgs,
)
from app.canvas.schemas import AppendOperation
from app.core.exceptions import (
    BadRequestError,
    CancellationRequestedError,
    ConflictError,
    NotFoundError,
)
from app.memory.schemas import MemoryMutationReceipt
from app.plans.schemas import CoverageReceipt

TOPIC_TOOL_NAMES = frozenset({"mark_coverage"})
SOURCE_TOOL_NAMES = frozenset({"search_source", "read_source_pages", "attach_source_to_topic"})

tutor_toolset = FunctionToolset[AppDeps]()


async def _filter_tutor_tools(ctx: RunContext[AppDeps], tool: ToolDefinition) -> bool:
    if tool.name in TOPIC_TOOL_NAMES and not ctx.deps.tool_availability.has_topic:
        return False
    return tool.name not in SOURCE_TOOL_NAMES or ctx.deps.tool_availability.has_source


tutor_agent = Agent[AppDeps, str](
    deps_type=AppDeps,
    name="tutor",
    system_prompt=TUTOR_SYSTEM_PROMPT,
    toolsets=[FilteredToolset(tutor_toolset, filter_func=_filter_tutor_tools)],
)


@tutor_toolset.tool(strict=True, sequential=True)
async def compose_canvas(
    ctx: RunContext[AppDeps],
    brief: ComposeBrief,
    placement: Literal["append"],
) -> CompositionReport:
    """Delegate one append-only teaching segment.

    Provide a self-contained brief with the audience, objective, grounding, neighborhood, constraints,
    style contract, and three-to-eight-block envelope. Set placement to append. Returns a
    receipts-derived report after accepted batches are visible.
    """
    return await _compose(ctx, brief, placement="append", scope=())


@tutor_toolset.tool(strict=True, sequential=True)
async def revise_canvas(
    ctx: RunContext[AppDeps],
    revision: ReviseCanvasArgs,
) -> CompositionReport | CanvasInspectionError:
    """Delegate an id-preserving revision of selected canvas blocks.

    Pass at most ten block ids and a precise revision instruction. The service reads their full payloads
    before composition and returns a receipts-derived report or a non-retryable state error.
    """
    try:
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
    brief = ComposeBrief.model_validate(
        {
            "schema_version": 1,
            "mode": "revise",
            "objective": revision.instruction,
            "depth": "standard",
            "audience": {
                "level": "mixed",
                "language": ctx.deps.study.language,
                "relevant_memory": (),
            },
            "constraints": ("Preserve the requested block identities.",),
            "style_contract": (),
            "block_count": {"minimum": 1, "maximum": min(3, len(focus_blocks))},
            "plan_item": None,
            "focus_blocks": focus_blocks,
            "source_policy": "general_knowledge",
            "grounding": (),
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
    committed_cursor = len(ctx.deps.canvas.committed)
    failure_cursor = len(ctx.deps.canvas.failures)
    composer_deps = replace(
        ctx.deps,
        composition_placement=placement,
        composition_scope=scope,
    )
    with logfire.span(
        "compose canvas",
        study_id=str(ctx.deps.study.study_id),
        run_id=str(ctx.deps.run_id),
        role="composer",
    ):
        result = await composer_agent.run(
            brief.model_dump_json(),
            deps=composer_deps,
            model=ctx.deps.composer_model.model,
            model_settings=ctx.deps.composer_model.settings,
            usage=ctx.usage,
            usage_limits=ctx.usage_limits,
            metadata={
                "study_id": str(ctx.deps.study.study_id),
                "run_id": str(ctx.deps.run_id),
                "role": "composer",
            },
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
    block_ids = tuple(block.id for patch in committed for block in patch.result.blocks)
    if committed:
        status: Literal["completed", "partial", "failed"] = "partial" if failures else "completed"
        canvas_version = committed[-1].result.canvas_version
    else:
        status = "failed"
        canvas_version = ctx.deps.canvas.expected_canvas_version
        if not failures:
            failures = (
                CompositionFailure(
                    code="no_committed_patches",
                    message="The Composer finished without a committed canvas patch.",
                    detail=None,
                ),
            )
    return CompositionReport(
        status=status,
        block_ids=block_ids,
        canvas_version=canvas_version,
        failures=failures,
        addressed_objectives=result.output.addressed_objectives,
    )


@tutor_toolset.tool(strict=True, sequential=True)
async def quick_block(
    ctx: RunContext[AppDeps],
    block: QuickBlock,
) -> BlockReceipt | PatchConflict:
    """Commit one permitted starter block to the canvas.

    Pass a complete whitelisted block with source references when applicable. Returns its committed id,
    revision, and canvas version or a non-retryable state error. A successful return is already visible.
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
        ctx.deps.record_failure(
            origin="tutor_quick",
            code=exc.code,
            message=exc.message,
            detail=exc.detail,
        )
        raise ModelRetry(f"Canvas validation rejected the quick block: {exc.message}") from exc
    except (ConflictError, NotFoundError) as exc:
        ctx.deps.record_failure(
            origin="tutor_quick",
            code=exc.code,
            message=exc.message,
            detail=exc.detail,
        )
        return PatchConflict(
            code=exc.code,
            message=exc.message,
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


@tutor_toolset.tool(strict=True)
async def inspect_canvas(
    ctx: RunContext[AppDeps],
    request: InspectCanvasArgs,
) -> CanvasInspection | CanvasInspectionError:
    """Read full payloads for up to ten current canvas blocks.

    Pass stable block ids from the digest when payload detail is required. Returns ordered block payloads
    or a non-retryable error naming ids that no longer belong to the study.
    """
    try:
        blocks = await ctx.deps.services.canvas_inspector.inspect(
            study_id=ctx.deps.study.study_id,
            block_ids=request.block_ids,
        )
    except (ConflictError, NotFoundError) as exc:
        return _inspection_error(exc)
    return CanvasInspection(
        blocks=tuple(
            CanvasBlockView(
                id=block.id,
                position=block.position,
                type=block.type,
                revision=block.revision,
                status=block.status,
                semantic_label=block.semantic_label,
                payload=block.payload,
                source_refs=tuple(block.source_refs or ()),
            )
            for block in blocks
        )
    )


@tutor_toolset.tool(strict=True, sequential=True)
async def remember_note(
    ctx: RunContext[AppDeps],
    note: RememberNoteArgs,
) -> MemoryMutationReceipt | CanvasInspectionError:
    """Upsert one durable learner-memory observation.

    Pass the intended scope, stable concept key, note kind, observation, and whether the learner stated
    it or it was inferred. Returns the updated note and an undo event id after the visible update commits.
    """
    try:
        return await ctx.deps.services.memory.remember_note(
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


@tutor_toolset.tool(strict=True, sequential=True)
async def resolve_note(
    ctx: RunContext[AppDeps],
    resolution: ResolveNoteArgs,
) -> MemoryMutationReceipt | CanvasInspectionError:
    """Resolve one learner-memory note without deleting its evidence.

    Pass the note id from injected memory and a concise resolution reason. Returns the changed note and an
    undo event id after the visible update commits, or a non-retryable state error.
    """
    try:
        return await ctx.deps.services.memory.resolve_note(
            study_id=ctx.deps.study.study_id,
            user_id=ctx.deps.study.user_id,
            run_id=ctx.deps.run_id,
            note_id=resolution.note_id,
            reason=resolution.reason,
        )
    except (ConflictError, NotFoundError) as exc:
        return _inspection_error(exc)


@tutor_toolset.tool(strict=True, sequential=True)
async def mark_coverage(
    ctx: RunContext[AppDeps],
    coverage: MarkCoverageArgs,
) -> CoverageReceipt | CanvasInspectionError:
    """Record the current study's coverage state for one existing plan item.

    Pass an existing plan item id, its state, and concise evidence. Returns the committed coverage receipt
    or a non-retryable state error; covered records cite this study as their evidence source.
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
    return CanvasInspectionError(code=exc.code, message=exc.message, detail=exc.detail)
