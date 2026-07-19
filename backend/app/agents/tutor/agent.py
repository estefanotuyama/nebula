from dataclasses import replace
from typing import Literal

import logfire
from pydantic_ai import Agent, ModelRetry, RunContext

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
from app.agents.tutor.schemas import QuickBlock
from app.canvas.schemas import AppendOperation
from app.core.exceptions import (
    BadRequestError,
    CancellationRequestedError,
    ConflictError,
    NotFoundError,
)

tutor_agent = Agent[AppDeps, str](
    deps_type=AppDeps,
    name="tutor",
    system_prompt=TUTOR_SYSTEM_PROMPT,
)


@tutor_agent.tool(strict=True, sequential=True)
async def compose_canvas(
    ctx: RunContext[AppDeps],
    brief: ComposeBrief,
    placement: Literal["append"],
) -> CompositionReport:
    """Delegate one self-contained teaching segment.

    Use it for a coherent multi-block lesson or revision, not a single annotation. Provide the complete
    audience, objective, grounding, neighborhood, constraints, style contract, and three-to-eight-block
    envelope in brief. Set placement to append. Expect a receipts-derived report; accepted batches are
    visible before this call returns.
    """
    committed_cursor = len(ctx.deps.canvas.committed)
    failure_cursor = len(ctx.deps.canvas.failures)
    composer_deps = replace(ctx.deps, composition_placement=placement)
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


@tutor_agent.tool(strict=True, sequential=True)
async def quick_block(
    ctx: RunContext[AppDeps],
    block: QuickBlock,
) -> BlockReceipt | PatchConflict:
    """Commit one small canvas annotation.

    Use it only when one supplied starter block fully serves the local need, not for a lesson arc. Pass
    a complete text/callout/key-points/code block with source references. Expect its committed id,
    revision, and version or a non-retryable state error. A successful return is already visible.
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
