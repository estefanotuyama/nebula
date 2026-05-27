"""Per-block worker dispatch for the orchestrator-worker pipeline.

Each ``PlannedBlock`` from the planner becomes exactly one LLM call here. The
worker forces a *single* tool call whose argument shape is the target block
schema — grammar-constrained on both supported providers (OpenAI strict
function-calling, DeepSeek strict tool-calling at the beta endpoint). Same
``openai`` SDK handles both via ``base_url`` swap.

On permanent failure (retries exhausted, length cap, safety block, or any
post-decode validation error), a worker degrades to a ``TextBlock`` containing
the brief. The section still renders; the failure is surfaced via telemetry
(``worker.degraded`` span attribute + structured log).

Why tool-calling and not ``response_format``: OpenAI supports both, but
DeepSeek strict mode is tool-only. Picking the lowest common denominator
keeps the dispatch code identical across providers and lets us swap with
a single env var (``WORKER_BASE_URL``). The schema reaches the model the
same way either path — as a JSON-schema constraint with ``strict: true``.

See ``docs/design/orchestrator-worker/`` for the full design and decisions.
"""

from __future__ import annotations

import asyncio
import logging
from dataclasses import replace
from typing import TYPE_CHECKING

from openai import (
    AsyncOpenAI,
    ContentFilterFinishReasonError,
    LengthFinishReasonError,
    OpenAIError,
    pydantic_function_tool,
)
from opentelemetry import trace
from pydantic import BaseModel, ValidationError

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
tracer = trace.get_tracer(__name__)

# Map planner block types to the Pydantic class the worker emits.
# Exhaustive over ``PlannedBlockType`` — extending the literal requires a new
# entry here (mypy / runtime KeyError surfaces the omission). The companion
# test ``test_schema_by_type_covers_every_planned_block_type`` pins it.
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
# burns the rate limit. Module-level so it spans every concurrent study.
_fanout_semaphore: asyncio.Semaphore | None = None


def _get_fanout_semaphore() -> asyncio.Semaphore:
    global _fanout_semaphore
    if _fanout_semaphore is None:
        _fanout_semaphore = asyncio.Semaphore(settings.GENERATION_FANOUT_CONCURRENCY)
    return _fanout_semaphore


def _worker_client() -> AsyncOpenAI:
    """Build the OpenAI-compatible client for the configured worker provider.

    Defaults to OpenAI's endpoint; setting ``WORKER_BASE_URL`` points the same
    SDK at any OpenAI-API-compatible provider (DeepSeek, vLLM, LiteLLM, etc.).
    Falls back to ``OPENAI_API_KEY`` when ``WORKER_API_KEY`` is empty so the
    common case (workers on OpenAI) needs no extra config.
    """
    api_key = settings.WORKER_API_KEY or settings.OPENAI_API_KEY
    if not api_key:
        raise GenerationError("WORKER_API_KEY / OPENAI_API_KEY not configured")
    kwargs: dict[str, object] = {"api_key": api_key}
    if settings.WORKER_BASE_URL:
        kwargs["base_url"] = settings.WORKER_BASE_URL
    return AsyncOpenAI(**kwargs)  # type: ignore[arg-type]


def _degraded_text_block(plan: PlannedBlock) -> TextBlock:
    """The standard degradation target — preserves the planner's brief so the
    section still has something to render, marked as a default-style text."""
    return TextBlock(id="blk_tmp", order=1, content=plan.brief, style="default")


def _provider_request_extras() -> dict[str, object]:
    """Provider-specific kwargs merged into the worker request.

    DeepSeek V4 models default to thinking mode, which the API refuses to
    combine with a forced ``tool_choice`` — the call returns
    ``400: Thinking mode does not support this tool_choice``. Disabling
    thinking via the documented ``thinking`` request object fixes it.

    OpenAI's API doesn't recognize the ``thinking`` field, so we only send
    it when the base URL points at DeepSeek. Other OpenAI-compatible
    providers (vLLM, LiteLLM, etc.) typically ignore unknown fields, but
    we stay conservative and only send what each provider needs.
    """
    base_url = (settings.WORKER_BASE_URL or "").lower()
    if "deepseek" in base_url:
        return {"extra_body": {"thinking": {"type": "disabled"}}}
    return {}


async def _call_worker_once(
    client: AsyncOpenAI,
    *,
    schema_cls: type[BaseModel],
    system_prompt: str,
    user_message: str,
) -> BaseModel:
    """Single worker request — one tool definition, forced via ``tool_choice``.

    The model is required to call the tool, so the response always carries
    parsed arguments (or an error finish_reason). Raises on length/safety/
    validation; caller decides whether to retry or degrade.
    """
    tool = pydantic_function_tool(schema_cls, name=schema_cls.__name__)
    completion = await client.chat.completions.parse(
        model=settings.WORKER_MODEL,
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_message},
        ],
        tools=[tool],
        tool_choice={
            "type": "function",
            "function": {"name": schema_cls.__name__},
        },
        temperature=settings.WORKER_TEMPERATURE,
        max_tokens=settings.WORKER_MAX_TOKENS,
        **_provider_request_extras(),
    )

    message = completion.choices[0].message
    if not message.tool_calls:
        # Should never happen with tool_choice forcing the call, but if the
        # provider returns plain text (e.g. a refusal phrased as content),
        # treat it as a parse failure for the retry layer to handle.
        raise ValidationError.from_exception_data(
            schema_cls.__name__,
            [{"type": "missing", "loc": ("tool_call",), "input": message}],
        )

    parsed = message.tool_calls[0].function.parsed_arguments
    if not isinstance(parsed, schema_cls):
        # ``parse`` should have validated this already; defensive guard.
        raise GenerationError(
            f"Worker for {schema_cls.__name__} returned wrong type: {type(parsed).__name__}"
        )
    return parsed


async def render_block(plan: PlannedBlock, ctx: WorkerContext) -> Block:
    """Dispatch one worker call for a planned block.

    Inline retry (1 + 2) for transient API errors and post-decode validation
    failures. ``LengthFinishReasonError`` and ``ContentFilterFinishReasonError``
    fail fast — retrying won't fix either. On permanent failure, degrades to
    a ``TextBlock`` containing the brief so the section still renders.
    """
    schema_cls = SCHEMA_BY_TYPE[plan.type]
    system_prompt = build_worker_system_prompt(plan.type, ctx.language)
    user_message = build_worker_user_message(plan, ctx)
    label = f"worker.{plan.type}"
    client = _worker_client()

    with tracer.start_as_current_span(f"orchestrator.{label}") as span:
        span.set_attribute("worker.block_type", plan.type)
        span.set_attribute("worker.brief_preview", plan.brief[:200])
        span.set_attribute("worker.model", settings.WORKER_MODEL)

        async with _get_fanout_semaphore():
            last_error_msg: str | None = None
            for attempt in range(_MAX_RETRIES + 1):
                if attempt > 0:
                    delay = _BASE_DELAY * (2 ** (attempt - 1))
                    await asyncio.sleep(delay)

                try:
                    block = await _call_worker_once(
                        client,
                        schema_cls=schema_cls,
                        system_prompt=system_prompt,
                        user_message=user_message,
                    )
                except LengthFinishReasonError as e:
                    last_error_msg = "length_cap"
                    span.record_exception(e)
                    break
                except ContentFilterFinishReasonError as e:
                    last_error_msg = "content_filter"
                    span.record_exception(e)
                    break
                except (OpenAIError, ValidationError) as e:
                    last_error_msg = str(e)[:500]
                    span.record_exception(e)
                    logger.warning(
                        "Worker %s attempt %d failed: %s",
                        label,
                        attempt + 1,
                        e,
                    )
                    continue
                else:
                    span.set_attribute("worker.degraded", False)
                    span.set_attribute("worker.attempts", attempt + 1)
                    return block  # type: ignore[return-value]

            span.set_attribute("worker.degraded", True)
            span.set_attribute("worker.degraded_reason", last_error_msg or "unknown")
            logger.warning(
                "Worker %s failed after retries; degrading to text. brief=%r reason=%s",
                label,
                plan.brief,
                last_error_msg,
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
    "SCHEMA_BY_TYPE",
    "WorkerContext",
    "render_block",
    "render_block_group",
]
