from typing import Annotated

from pydantic import Field, ValidationError
from pydantic_ai import Agent, ModelRetry, RunContext, ToolOutput

from app.agents.composer.prompts import COMPOSER_SYSTEM_PROMPT
from app.agents.composer.schemas import (
    BlockReceipt,
    CanvasNeighborhood,
    ComposerCompletion,
    ComposerPatchOperation,
    FocusBlock,
    IllustrationQueueReceipt,
    PatchConflict,
    PatchReceipt,
    QueueIllustrationArgs,
)
from app.agents.deps import AppDeps
from app.canvas.schemas import (
    AppendOperation,
    IllustrationBlock,
    PatchResult,
    ReplaceOperation,
    SourceRef,
)
from app.core.exceptions import (
    BadRequestError,
    CancellationRequestedError,
    ConflictError,
    NotFoundError,
    StaleCanvasVersionError,
    rejected_items,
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


@composer_agent.tool(strict=True, sequential=True, retries=2)
async def apply_canvas_patch(
    ctx: RunContext[AppDeps],
    # Schema-only: let PatchCommand reject oversized batches inside the tool for an actionable retry.
    operations: Annotated[
        tuple[ComposerPatchOperation, ...], Field(json_schema_extra={"minItems": 1, "maxItems": 3})
    ],
) -> PatchReceipt | PatchConflict:
    """Commit one ready canvas batch of at most three blocks total.

    Use it for one coherent group, not drafts. Under a compose brief prefer one append
    operation containing one to three blocks per call; repeat calls for more blocks. Under a revise
    brief pass up to three replace operations per call, one per focus block, each carrying that
    block's id and its revision from the brief. The two never mix. Expect committed ids and versions
    or a non-retryable state error. Every target id and revision must come from the brief's canvas
    scope. Every source reference must come from the brief's grounding pages.
    """
    if ctx.deps.composition_placement == "append" and any(
        not isinstance(operation, AppendOperation) for operation in operations
    ):
        raise ModelRetry("This composition is append-only; replace the proposed operation with append.")
    if ctx.deps.composition_placement == "revise":
        wrong_types = {
            operation.op for operation in operations if not isinstance(operation, ReplaceOperation)
        }
        if wrong_types:
            raise ModelRetry(
                "This revision accepts replace operations only; rejected operation type(s): "
                f"{', '.join(sorted(wrong_types))}."
            )
        rejected_ids = {
            operation.block_id
            for operation in operations
            if isinstance(operation, ReplaceOperation)
            and operation.block_id not in ctx.deps.composition_scope
        }
        if rejected_ids:
            allowed_ids = ", ".join(str(block_id) for block_id in ctx.deps.composition_scope[:8])
            raise ModelRetry(
                f"Out-of-scope block_id(s): {', '.join(sorted(map(str, rejected_ids)))}. "
                f"Exact permitted focus block_id(s): {allowed_ids}."
            )
    try:
        result = await ctx.deps.commit_patch(
            operations,
            origin="composer",
            tool_call_id=ctx.tool_call_id,
        )
    except CancellationRequestedError:
        raise
    except ValidationError as exc:
        # The command is built inside commit_patch, so a payload the schema rejects never reaches the
        # service and raises no BadRequestError. A retryable model mistake is not an outcome, so the
        # failure list is append-only and feeds the receipts-derived CompositionReport; recording a
        # slip the model then recovers from reported a finished composition as partial forever.
        raise ModelRetry(
            f"The patch was rejected before it reached the canvas: {_first_validation_message(exc)}. "
            "Commit at most three blocks per call and repeat the call for the rest."
        ) from exc
    except BadRequestError as exc:
        # Not recorded, for the same reason: the model is being handed this back to fix.
        raise ModelRetry(f"Canvas validation rejected the patch: {exc.message}{rejected_items(exc)}") from exc
    except StaleCanvasVersionError as exc:
        raise ModelRetry(exc.message) from exc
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


@composer_agent.tool(strict=True)
async def inspect_canvas(ctx: RunContext[AppDeps]) -> CanvasNeighborhood:
    """Read at most ten canvas blocks ending where this composition lands.

    Takes no arguments: the application scopes the read to this Study and to the blocks under revision,
    or to the canvas tail for an append. Call it once before authoring, to see at most ten blocks ending
    where this segment lands and which section it continues. Do not call it to re-read the brief's focus
    blocks, which already carry their full payloads, and do not call it to discover ids to patch — the
    brief's canvas scope stays the only scope you may write. Returns the blocks in canvas order with
    their payloads and source references.
    """
    blocks = await ctx.deps.services.canvas_inspector.neighborhood(
        study_id=ctx.deps.study.study_id,
        anchor_ids=ctx.deps.composition_scope,
    )
    return CanvasNeighborhood(
        blocks=tuple(
            FocusBlock(
                block_id=block.id,
                type=block.type,
                revision=block.revision,
                semantic_label=block.semantic_label,
                payload=block.payload,
                source_refs=tuple(SourceRef.model_validate(ref) for ref in block.source_refs or ()),
            )
            for block in blocks
        )
    )


@composer_agent.tool(strict=True, sequential=True)
async def queue_illustration(
    ctx: RunContext[AppDeps],
    request: QueueIllustrationArgs,
) -> IllustrationQueueReceipt | PatchConflict:
    """Queue one SVG illustration and return its pending canvas block.

    Use for subject-standard notation or geometry that structured blocks cannot preserve faithfully,
    or for a visual metaphor that prose cannot quickly establish. Under compose, omit block_id and
    expected_revision. Under revise, target an existing illustration in the brief's focus with its id
    and revision; the current drawing stays visible while its update runs and remains if it fails.
    Supply a fallback for new drawings; under revise it is ignored in favor of the existing drawing.
    Say what the drawing must show, not how to draw it. The canvas prints the title under the drawing;
    put caveats and explanation in a text block, never in the request. The drawing is
    produced asynchronously; a queue receipt does not mean it has finished.
    The Illustrator never sees your brief, so the request's audience is where the brief's own audience
    level and language reach it. The canvas swap arrives later.
    """
    if ctx.deps.composition_placement == "revise" and request.block_id not in ctx.deps.composition_scope:
        raise ModelRetry("This revision may update only an illustration in the requested focus.")
    if ctx.deps.composition_placement == "append" and request.block_id is not None:
        raise ModelRetry("This composition is append-only; omit the illustration target.")
    placeholder = IllustrationBlock(
        title=request.request.title,
        alt_text=request.request.alt_text,
        description=request.request.description,
        source_refs=request.request.source_refs,
    )
    job_request: dict[str, object] = {
        "request": request.request.model_dump(mode="json"),
        "fallback": request.fallback.model_dump(mode="json"),
    }
    try:
        result = await ctx.deps.queue_illustration(
            placeholder,
            request.fallback.source_refs,
            job_request,
            tool_call_id=ctx.tool_call_id,
            target_block_id=request.block_id,
            expected_block_revision=request.expected_revision,
        )
    except CancellationRequestedError:
        raise
    except BadRequestError as exc:
        ctx.deps.record_failure(origin="job", code=exc.code, message=exc.message, detail=exc.detail)
        raise ModelRetry(
            f"The illustration request was rejected: {exc.message}{rejected_items(exc)}"
        ) from exc
    except StaleCanvasVersionError as exc:
        raise ModelRetry(exc.message) from exc
    except (ConflictError, NotFoundError) as exc:
        ctx.deps.record_failure(origin="job", code=exc.code, message=exc.message, detail=exc.detail)
        return PatchConflict(code=exc.code, message=exc.message, detail=exc.detail)
    return IllustrationQueueReceipt(
        job_id=result.job_id,
        block_id=result.block_id,
        canvas_version=result.canvas_version,
        event_seq=result.event_seq,
    )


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


def _first_validation_message(exc: ValidationError) -> str:
    """The one sentence a model can act on, out of pydantic's multi-error report."""
    errors = exc.errors()
    if not errors:
        return "the patch payload was invalid"
    return str(errors[0].get("msg", "the patch payload was invalid")).removeprefix("Value error, ")
