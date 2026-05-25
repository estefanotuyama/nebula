"""Per-block worker dispatch for the orchestrator-worker pipeline.

Each ``PlannedBlock`` from the planner becomes exactly one Gemini call here.
The worker uses a *narrow* response schema (just the target block model, no
union, no array), a tight token cap, and ``thinking_budget=0`` — there's
nothing left to deliberate about: the planner picked the type and wrote the
brief, the schema picks the shape.

On permanent failure (after retries), a worker degrades to a ``TextBlock``
containing the brief. The section still renders; the failure is surfaced via
telemetry (``worker.degraded`` span attribute + structured log).

See ``docs/design/orchestrator-worker/`` for the full design and decisions.
"""

from __future__ import annotations

import asyncio
import logging
from dataclasses import replace
from typing import TYPE_CHECKING

from google import genai
from google.genai import types
from opentelemetry import trace
from pydantic import BaseModel

from app.core.config import settings
from app.core.exceptions import GenerationError
from app.core.llm_retry import call_with_retry
from app.generation.schemas import (
    AnalogyBlock,
    Block,
    CalloutBlock,
    CodeBlock,
    ComparisonBlock,
    DiagramBlock,
    FormulaBlock,
    InteractiveBlock,
    KeyPointsBlock,
    MisconceptionBlock,
    PredictRevealBlock,
    QuizBlock,
    TextBlock,
    TimelineBlock,
    WorkedExampleBlock,
)
from app.generation.workers.base import WorkerContext
from app.generation.workers.prompts import (
    build_worker_system_prompt,
    build_worker_user_message,
)
from app.learn.schemas import PlannedBlock, PlannedBlockType

if TYPE_CHECKING:
    from collections.abc import Iterable

logger = logging.getLogger(__name__)
tracer = trace.get_tracer(__name__)

# Map planner block types to the Pydantic class the worker emits.
# Exhaustive over ``PlannedBlockType`` — extending the literal requires a new
# entry here (mypy / runtime KeyError surfaces the omission).
SCHEMA_BY_TYPE: dict[PlannedBlockType, type[BaseModel]] = {
    "text": TextBlock,
    "callout": CalloutBlock,
    "key_points": KeyPointsBlock,
    "comparison": ComparisonBlock,
    "timeline": TimelineBlock,
    "diagram": DiagramBlock,
    "formula": FormulaBlock,
    "code": CodeBlock,
    "interactive": InteractiveBlock,
    "quiz": QuizBlock,
    "analogy": AnalogyBlock,
    "worked_example": WorkedExampleBlock,
    "misconception": MisconceptionBlock,
    "predict_reveal": PredictRevealBlock,
}


# Bounds concurrent Gemini calls across the whole process. The orchestrator
# fans out one call per planned block — with 5 sections x 3 blocks + preamble
# that's ~18 calls, well past safe parallelism without a cap. Module-level so
# it spans every concurrent study generation.
_fanout_semaphore: asyncio.Semaphore | None = None


def _get_fanout_semaphore() -> asyncio.Semaphore:
    global _fanout_semaphore
    if _fanout_semaphore is None:
        _fanout_semaphore = asyncio.Semaphore(settings.GENERATION_FANOUT_CONCURRENCY)
    return _fanout_semaphore


def _worker_config(system_prompt: str, schema_cls: type[BaseModel]) -> types.GenerateContentConfig:
    """Build the Gemini config used by every worker call.

    Fixed across worker types: zero thinking budget (the planner pre-resolved
    pedagogy; the schema pre-resolves shape — nothing to deliberate), a tight
    output cap (1500 tokens is comfortable headroom for the largest block),
    and ``response_schema`` set to one block class with no union or array.
    """
    return types.GenerateContentConfig(
        temperature=settings.GEMINI_TEMPERATURE,
        max_output_tokens=settings.GEMINI_WORKER_MAX_OUTPUT_TOKENS,
        thinking_config=types.ThinkingConfig(
            thinking_budget=0,
            include_thoughts=False,
        ),
        response_mime_type="application/json",
        response_schema=schema_cls,
        system_instruction=system_prompt,
    )


async def render_block(plan: PlannedBlock, ctx: WorkerContext) -> Block:
    """Dispatch one worker call for a planned block.

    Goes through ``call_with_retry`` for transient failure + fallback parse.
    On permanent failure, degrades to a ``TextBlock`` containing the brief —
    the study still completes; the failure is logged + traced.
    """
    if not settings.GEMINI_API_KEY:
        raise GenerationError("GEMINI_API_KEY not configured")

    schema_cls = SCHEMA_BY_TYPE[plan.type]
    system_prompt = build_worker_system_prompt(plan.type, ctx.language)
    user_message = build_worker_user_message(plan, ctx)
    config = _worker_config(system_prompt, schema_cls)

    client = genai.Client(api_key=settings.GEMINI_API_KEY)

    async def _request() -> object:
        return await client.aio.models.generate_content(
            model=settings.GEMINI_MODEL,
            contents=[types.Part(text=user_message)],
            config=config,
        )

    label = f"worker.{plan.type}"

    with tracer.start_as_current_span(f"orchestrator.{label}") as span:
        span.set_attribute("worker.block_type", plan.type)
        span.set_attribute("worker.brief_preview", plan.brief[:200])

        async with _get_fanout_semaphore():
            try:
                block = await call_with_retry(
                    request_fn=_request,
                    schema_cls=schema_cls,
                    label=label,
                )
            except GenerationError as e:
                span.set_attribute("worker.degraded", True)
                span.set_attribute("worker.degraded_reason", e.message[:500])
                logger.warning(
                    "Worker %s failed after retries; degrading to text. brief=%r err=%s",
                    plan.type,
                    plan.brief,
                    e.message,
                )
                return TextBlock(
                    id="blk_tmp",
                    order=1,
                    content=plan.brief,
                    style="default",
                )

        span.set_attribute("worker.degraded", False)
        return block


async def render_block_group(
    planned: list[PlannedBlock],
    base_ctx: WorkerContext,
) -> list[Block]:
    """Render a group of planned blocks (a section or the preamble) in parallel.

    Each worker sees the *briefs* of its siblings (not their rendered output)
    so it can shape its content to fit the group's arc without serializing
    rendering. See decision #7 in DECISIONS.md.
    """
    tasks: list[asyncio.Task[Block]] = []
    for i, plan in enumerate(planned):
        siblings = _sibling_briefs(planned, exclude_index=i)
        ctx = replace(base_ctx, sibling_briefs=siblings)
        tasks.append(asyncio.create_task(render_block(plan, ctx)))
    return list(await asyncio.gather(*tasks))


def _sibling_briefs(
    planned: Iterable[PlannedBlock],
    exclude_index: int,
) -> list[tuple[str, str]]:
    return [(p.type, p.brief) for j, p in enumerate(planned) if j != exclude_index]


__all__ = [
    "SCHEMA_BY_TYPE",
    "WorkerContext",
    "render_block",
    "render_block_group",
]
