from pydantic_ai import Agent, ModelRetry, RunContext, ToolOutput

from app.agents.composer.prompts import COMPOSER_SYSTEM_PROMPT
from app.agents.composer.schemas import (
    BlockReceipt,
    ComposerCompletion,
    PatchConflict,
    PatchReceipt,
)
from app.agents.deps import AppDeps
from app.canvas.schemas import AppendOperation, PatchOperation, PatchResult, ReplaceOperation
from app.core.exceptions import (
    BadRequestError,
    CancellationRequestedError,
    ConflictError,
    NotFoundError,
)

composer_agent = Agent[AppDeps, ComposerCompletion](
    deps_type=AppDeps,
    name="composer",
    system_prompt=COMPOSER_SYSTEM_PROMPT,
    output_type=ToolOutput(
        ComposerCompletion,
        name="composition_complete",
        description=(
            "Finish after the canvas patch attempts and return semantic coverage plus advisory status, "
            "block ids, and failures; the application replaces state claims with committed receipt data."
        ),
        strict=True,
    ),
)


@composer_agent.tool(strict=True, sequential=True)
async def apply_canvas_patch(
    ctx: RunContext[AppDeps],
    operations: tuple[PatchOperation, ...],
) -> PatchReceipt | PatchConflict:
    """Commit one ready canvas batch.

    Use it for one coherent group, not drafts. Pass ordered append/insert/replace operations affecting
    at most three blocks. Expect committed ids and versions or a non-retryable state error. Every target
    id, revision, and source reference must come from the brief's canvas scope.
    """
    if ctx.deps.composition_placement == "append" and any(
        not isinstance(operation, AppendOperation) for operation in operations
    ):
        raise ModelRetry("This composition is append-only; replace the proposed operation with append.")
    if ctx.deps.composition_placement == "revise" and any(
        not isinstance(operation, ReplaceOperation) or operation.block_id not in ctx.deps.composition_scope
        for operation in operations
    ):
        raise ModelRetry("This revision may replace only the requested canvas blocks.")
    try:
        result = await ctx.deps.commit_patch(
            operations,
            origin="composer",
            tool_call_id=ctx.tool_call_id,
        )
    except CancellationRequestedError:
        raise
    except BadRequestError as exc:
        ctx.deps.record_failure(
            origin="composer",
            code=exc.code,
            message=exc.message,
            detail=exc.detail,
        )
        raise ModelRetry(f"Canvas validation rejected the patch: {exc.message}") from exc
    except (ConflictError, NotFoundError) as exc:
        ctx.deps.record_failure(
            origin="composer",
            code=exc.code,
            message=exc.message,
            detail=exc.detail,
        )
        return PatchConflict(
            code=exc.code,
            message=exc.message,
            detail=exc.detail,
        )
    return _patch_receipt(result)


def _patch_receipt(result: PatchResult) -> PatchReceipt:
    blocks = tuple(
        BlockReceipt(
            command_id=result.command_id,
            block_id=block.id,
            revision=block.revision,
            canvas_version=result.canvas_version,
            event_seq=result.event_seq,
            warnings=(),
        )
        for block in result.blocks
    )
    return PatchReceipt(
        command_id=result.command_id,
        canvas_version=result.canvas_version,
        event_seq=result.event_seq,
        blocks=blocks,
        warnings=(),
    )
