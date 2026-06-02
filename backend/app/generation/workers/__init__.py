"""Per-block worker dispatch for the orchestrator-worker pipeline.

Each ``PlannedBlock`` from the planner becomes exactly one LLM call here.
The worker forces a single grammar-constrained output whose shape is the
target block's Pydantic class — Pydantic AI handles this via OpenAI
Structured Outputs / strict tool-calling under the hood.

On permanent failure (retries exhausted, length cap, safety block, or any
post-decode validation error), a worker degrades to a ``TextBlock``
containing the brief. The section still renders; the failure is surfaced
via Logfire spans + structured logs.

Provider portability: set ``WORKER_BASE_URL`` to point at any
OpenAI-API-compatible provider (DeepSeek, vLLM, LiteLLM, …). Falls back
to OpenAI's endpoint when unset.

See ``docs/design/orchestrator-worker/`` for the full design and decisions.
"""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

import httpx
import logfire
from pydantic import BaseModel
from pydantic_ai import Agent, RunContext
from pydantic_ai.exceptions import (
    ContentFilterError,
    IncompleteToolCall,
    ModelAPIError,
    UnexpectedModelBehavior,
)
from pydantic_ai.models.openai import OpenAIChatModel
from pydantic_ai.providers.openai import OpenAIProvider

from app.core.config import settings
from app.core.exceptions import GenerationError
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

# Map planner block types to the Pydantic class the worker emits.
# Exhaustive over ``PlannedBlockType`` — extending the literal requires a new
# entry here. The companion test
# ``test_schema_by_type_covers_every_planned_block_type`` pins it.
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

# One initial attempt + this many retries. Matches the planner's shape.
_MAX_RETRIES = 2
_BASE_DELAY = 1.0

# Bounds concurrent worker calls across the whole process. With ~30 blocks
# per study fanned out at once, an unbounded gather hammers the provider and
# burns the rate limit.
_fanout_semaphore: asyncio.Semaphore | None = None


def _get_fanout_semaphore() -> asyncio.Semaphore:
    global _fanout_semaphore
    if _fanout_semaphore is None:
        _fanout_semaphore = asyncio.Semaphore(settings.GENERATION_FANOUT_CONCURRENCY)
    return _fanout_semaphore


@dataclass
class _WorkerDeps:
    language: str
    plan_type: PlannedBlockType


def _build_worker_model() -> OpenAIChatModel:
    """Build the OpenAI-compatible model for the configured worker provider.

    Defaults to OpenAI's endpoint; setting ``WORKER_BASE_URL`` points the same
    SDK at any OpenAI-API-compatible provider. Falls back to
    ``OPENAI_API_KEY`` when ``WORKER_API_KEY`` is empty so the common case
    (workers on OpenAI) needs no extra config.
    """
    api_key = settings.WORKER_API_KEY or settings.OPENAI_API_KEY
    if not api_key:
        raise GenerationError("WORKER_API_KEY / OPENAI_API_KEY not configured")
    provider_kwargs: dict[str, str] = {"api_key": api_key}
    if settings.WORKER_BASE_URL:
        provider_kwargs["base_url"] = settings.WORKER_BASE_URL
    return OpenAIChatModel(
        settings.WORKER_MODEL,
        provider=OpenAIProvider(**provider_kwargs),
    )


# One shared model (one httpx pool) behind all 14 agents. The agents differ
# only by ``output_type``; they have no reason to each own a connection pool.
# Lazily built so import + tests stay cheap without an API key configured.
_worker_model: OpenAIChatModel | None = None

# One Agent per block type — each has a distinct ``output_type`` because the
# block schemas are different shapes. Cached lazily for the same reason.
_worker_agents: dict[PlannedBlockType, Agent[_WorkerDeps, BaseModel]] = {}


def _get_worker_model() -> OpenAIChatModel:
    global _worker_model
    if _worker_model is None:
        _worker_model = _build_worker_model()
    return _worker_model


def _get_worker_agent(block_type: PlannedBlockType) -> Agent[_WorkerDeps, BaseModel]:
    if block_type in _worker_agents:
        return _worker_agents[block_type]

    schema_cls = SCHEMA_BY_TYPE[block_type]
    agent = Agent(
        _get_worker_model(),
        output_type=schema_cls,
        deps_type=_WorkerDeps,
        name=f"worker.{block_type}",
        model_settings={
            "temperature": settings.WORKER_TEMPERATURE,
            "max_tokens": settings.WORKER_MAX_TOKENS,
            "timeout": settings.WORKER_REQUEST_TIMEOUT,
        },
        output_retries=2,
    )

    @agent.instructions
    def _system_prompt(ctx: RunContext[_WorkerDeps]) -> str:
        return build_worker_system_prompt(ctx.deps.plan_type, ctx.deps.language)

    _worker_agents[block_type] = agent
    return agent


# Sentinel id stamped on degraded blocks so the orchestrator can detect
# degradation after the fact (a degraded TextBlock is otherwise
# indistinguishable from a real one). Cleared by the orchestrator's renumber.
DEGRADED_BLOCK_ID = "blk_degraded"


def _degraded_text_block(plan: PlannedBlock) -> TextBlock:
    """The standard degradation target — preserves the planner's brief so the
    section still has something to render, marked with the degraded sentinel id.

    Strips a leading ``<type>:`` widget prefix so an internal brief like
    ``"slider_chart: walk through cost vs hit-rate"`` doesn't leak that prefix
    into student-facing prose.
    """
    content = plan.brief
    prefix = f"{plan.type}:"
    if content.startswith(prefix):
        content = content[len(prefix) :].lstrip()
    return TextBlock(id=DEGRADED_BLOCK_ID, order=1, content=content, style="default")


async def render_block(plan: PlannedBlock, ctx: WorkerContext) -> Block:
    """Dispatch one worker call for a planned block.

    Inline retry (1 + 2) for transient API errors. ``IncompleteToolCall`` and
    ``ContentFilterError`` fail fast — retrying won't fix either. On permanent
    failure, degrades to a ``TextBlock`` containing the brief so the section
    still renders.
    """
    agent = _get_worker_agent(plan.type)
    deps = _WorkerDeps(language=ctx.language, plan_type=plan.type)
    user_message = build_worker_user_message(plan, ctx)

    with logfire.span("worker.{block_type}", block_type=plan.type, brief=plan.brief[:200]):
        async with _get_fanout_semaphore():
            last_error_msg: str | None = None
            for attempt in range(_MAX_RETRIES + 1):
                if attempt > 0:
                    delay = _BASE_DELAY * (2 ** (attempt - 1))
                    await asyncio.sleep(delay)

                try:
                    result = await agent.run(user_message, deps=deps)
                # ContentFilterError and IncompleteToolCall are subclasses of
                # UnexpectedModelBehavior — they MUST be caught before it.
                # Both are permanent: retrying with the same input/cap won't
                # change the verdict, so we break instead of looping.
                except ContentFilterError:
                    last_error_msg = "content_filter"
                    break
                except IncompleteToolCall:
                    last_error_msg = "length_cap"
                    break
                except (ModelAPIError, UnexpectedModelBehavior, httpx.TimeoutException) as e:
                    last_error_msg = str(e)[:500]
                    logger.warning(
                        "Worker %s attempt %d failed: %s",
                        plan.type,
                        attempt + 1,
                        e,
                    )
                    continue
                else:
                    # ``output_type`` per agent is a Block subclass, but the
                    # shared dict widens it to BaseModel — runtime value is a
                    # Block, so the return contract holds.
                    return result.output  # type: ignore[return-value]

            logfire.warn(
                "Worker {block_type} degraded to text after retries",
                block_type=plan.type,
                brief=plan.brief,
                reason=last_error_msg or "unknown",
            )
            return _degraded_text_block(plan)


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
    "DEGRADED_BLOCK_ID",
    "SCHEMA_BY_TYPE",
    "WorkerContext",
    "render_block",
    "render_block_group",
]
