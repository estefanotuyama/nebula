from __future__ import annotations

import asyncio
import logging
from collections.abc import Sequence

from openai import (
    AsyncOpenAI,
    ContentFilterFinishReasonError,
    LengthFinishReasonError,
    OpenAIError,
)
from opentelemetry import trace
from pydantic import ValidationError

from app.core.config import settings
from app.core.exceptions import GenerationError
from app.learn.planner_prompts import (
    build_planner_system_prompt,
    build_planner_user_message,
)
from app.learn.schemas import IntakeChatMessage, StudyOutline

logger = logging.getLogger(__name__)
tracer = trace.get_tracer(__name__)

# Same shape as the Gemini retry helper: one immediate try + two retries with
# exponential backoff. Planner is a one-shot call (no fanout), so a tight
# loop here is simpler than generalizing call_with_retry to two providers.
_MAX_RETRIES = 2
_BASE_DELAY = 2.0


async def plan_study(
    transcript: Sequence[IntakeChatMessage],
    language: str,
    feedback: str | None = None,
) -> StudyOutline:
    """Plan a study from an intake transcript via OpenAI Structured Outputs.

    Why OpenAI here and not Gemini: the planner schema is hierarchical
    (``sections x blocks`` with array bounds and a ``SectionColor`` enum) and
    overflows Gemini's grammar compiler — ``400 INVALID_ARGUMENT: too many
    states for serving``. OpenAI Structured Outputs handles schemas of this
    shape with published headroom (5000 properties, 5 levels nesting, 1000
    enum values). Workers (one block per call) stay on Gemini because their
    schemas are flat and small — Gemini is fast and cheap there.

    :param transcript: Intake chat messages.
    :param language: Output language for user-facing outline text.
    :param feedback: Optional revision instruction from the student.
    :returns: Structured StudyOutline.
    :raises GenerationError: If API key missing or planning fails after retries.
    """
    if not settings.OPENAI_API_KEY:
        raise GenerationError("OPENAI_API_KEY not configured")

    if not transcript:
        raise GenerationError("Cannot plan a study from an empty transcript")

    client = AsyncOpenAI(api_key=settings.OPENAI_API_KEY)
    system_prompt = build_planner_system_prompt(language)
    user_message = build_planner_user_message(transcript, feedback)

    last_error: GenerationError | None = None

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

        with tracer.start_as_current_span("openai.planner") as span:
            span.set_attribute("llm.label", "planner")
            span.set_attribute("llm.provider", "openai")
            span.set_attribute("llm.model", settings.PLANNER_MODEL)
            span.set_attribute("llm.attempt", attempt + 1)

            try:
                completion = await client.chat.completions.parse(
                    model=settings.PLANNER_MODEL,
                    messages=[
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_message},
                    ],
                    response_format=StudyOutline,
                    temperature=settings.PLANNER_TEMPERATURE,
                    max_tokens=settings.PLANNER_MAX_TOKENS,
                )
            except LengthFinishReasonError as e:
                # Token cap hit — retrying with the same cap won't help.
                span.record_exception(e)
                raise GenerationError("OpenAI planner hit max_tokens — output may be too large") from e
            except ContentFilterFinishReasonError as e:
                # Safety refusal — retrying won't change the outcome.
                span.record_exception(e)
                raise GenerationError("OpenAI planner output was blocked by content filters") from e
            except (OpenAIError, ValidationError) as e:
                # Narrowed from `except Exception` so programming bugs
                # (AttributeError, KeyError) surface immediately instead of
                # being retried three times. OpenAIError is the SDK's base for
                # APIError, APIConnectionError, RateLimitError, etc.
                #
                # ValidationError covers the case where OpenAI returns a
                # response that's JSON-schema-valid but fails our Pydantic
                # post-decode checks (e.g. a model_validator). With the type
                # field re-promoted to Literal, this path is unlikely — but
                # cheap to keep as defense-in-depth, and matches the same
                # retry shape as transient API errors.
                span.record_exception(e)
                last_error = GenerationError(f"OpenAI planner API error: {e}")
                logger.warning("OpenAI API error for planner (attempt %d): %s", attempt + 1, e)
                continue

            usage = completion.usage
            if usage is not None:
                span.set_attribute("llm.usage.prompt_tokens", usage.prompt_tokens or 0)
                span.set_attribute("llm.usage.completion_tokens", usage.completion_tokens or 0)
                span.set_attribute("llm.usage.total_tokens", usage.total_tokens or 0)
                logger.info(
                    "OpenAI usage for planner (attempt %d): prompt=%s completion=%s total=%s",
                    attempt + 1,
                    usage.prompt_tokens,
                    usage.completion_tokens,
                    usage.total_tokens,
                )

            message = completion.choices[0].message

            # Explicit refusal (model declined the request) — distinct from a
            # safety-filtered finish_reason, which raises above.
            if message.refusal:
                span.set_attribute("llm.refused", True)
                raise GenerationError(f"OpenAI planner refused: {message.refusal}")

            parsed = message.parsed
            if parsed is None:
                # Shouldn't happen with .parse() unless the SDK glitched.
                span.set_attribute("llm.parsed", False)
                last_error = GenerationError("OpenAI planner returned no parsed output")
                logger.warning("OpenAI planner returned no parsed output (attempt %d)", attempt + 1)
                continue

            span.set_attribute("llm.parsed", True)
            return parsed

    if last_error is None:
        raise GenerationError(f"OpenAI planner failed after {_MAX_RETRIES + 1} attempts")
    raise last_error
