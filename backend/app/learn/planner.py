"""Plan a study from an intake transcript via OpenAI Structured Outputs.

The planner schema is hierarchical (``sections x blocks`` with array bounds
and a ``SectionColor`` enum) and overflows Gemini's grammar compiler
(``400 INVALID_ARGUMENT: too many states for serving``). OpenAI handles
schemas of this shape with published headroom (5000 properties, 5 levels
nesting, 1000 enum values), so the planner runs there. Workers (one block
per call) live in ``app/generation/workers``.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Sequence
from dataclasses import dataclass

import httpx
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
from app.learn.planner_prompts import (
    build_planner_system_prompt,
    build_planner_user_message,
)
from app.learn.schemas import IntakeChatMessage, StudyOutline

logger = logging.getLogger(__name__)

# One immediate try + two retries with exponential backoff. Pydantic AI
# handles tool-validation retries internally via ``output_retries``; this
# outer loop covers transient network/provider errors.
_MAX_RETRIES = 2
_BASE_DELAY = 2.0


@dataclass
class _PlannerDeps:
    language: str


def _build_agent() -> Agent[_PlannerDeps, StudyOutline]:
    if not settings.OPENAI_API_KEY:
        # Defer the failure until first call (instead of at import time) so
        # tests + tooling can import this module without a key configured.
        raise GenerationError("OPENAI_API_KEY not configured")

    model = OpenAIChatModel(
        settings.PLANNER_MODEL,
        provider=OpenAIProvider(api_key=settings.OPENAI_API_KEY),
    )
    agent = Agent(
        model,
        output_type=StudyOutline,
        deps_type=_PlannerDeps,
        name="planner",
        model_settings={
            "temperature": settings.PLANNER_TEMPERATURE,
            "max_tokens": settings.PLANNER_MAX_TOKENS,
            "timeout": settings.PLANNER_REQUEST_TIMEOUT,
        },
        output_retries=2,
    )

    @agent.instructions
    def _system_prompt(ctx: RunContext[_PlannerDeps]) -> str:
        return build_planner_system_prompt(ctx.deps.language)

    return agent


# Module-level singleton — the agent is cheap to keep around, and recreating
# it per call would lose Pydantic AI's connection reuse. Lazily built so
# import succeeds without the API key.
_agent: Agent[_PlannerDeps, StudyOutline] | None = None


def _get_agent() -> Agent[_PlannerDeps, StudyOutline]:
    global _agent
    if _agent is None:
        _agent = _build_agent()
    return _agent


async def plan_study(
    transcript: Sequence[IntakeChatMessage],
    language: str,
    feedback: str | None = None,
) -> StudyOutline:
    """Plan a study from an intake transcript.

    :param transcript: Intake chat messages.
    :param language: Output language for user-facing outline text.
    :param feedback: Optional revision instruction from the student.
    :returns: Structured StudyOutline.
    :raises GenerationError: If API key missing or planning fails after retries.
    """
    if not transcript:
        raise GenerationError("Cannot plan a study from an empty transcript")

    agent = _get_agent()
    user_message = build_planner_user_message(transcript, feedback)
    deps = _PlannerDeps(language=language)

    last_error: Exception | None = None
    for attempt in range(_MAX_RETRIES + 1):
        if attempt > 0:
            delay = _BASE_DELAY * (2 ** (attempt - 1))
            logger.warning(
                "Retrying planner (attempt %d/%d) after %.1fs",
                attempt + 1,
                _MAX_RETRIES + 1,
                delay,
            )
            await asyncio.sleep(delay)

        try:
            result = await agent.run(user_message, deps=deps)
            return result.output
        except ContentFilterError as e:
            raise GenerationError("Planner output was blocked by content filters") from e
        except IncompleteToolCall as e:
            raise GenerationError("Planner hit max_tokens — output may be too large") from e
        except (ModelAPIError, UnexpectedModelBehavior, httpx.TimeoutException) as e:
            last_error = e
            logger.warning("Planner attempt %d failed: %s", attempt + 1, e)
            continue

    raise GenerationError(f"Planner failed after {_MAX_RETRIES + 1} attempts: {last_error}")
