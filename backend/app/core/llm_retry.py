"""Shared retry / parse helper for Gemini structured-output calls.

Both the planner and the section renderer share the same failure modes:
- Transient API errors → retry with exponential backoff.
- ``response.parsed is None`` after a ``STOP`` finish → try a manual JSON parse
  as fallback (handles cases where the SDK's auto-parse glitches but the raw
  text is valid).
- Safety blocks and token overflows → fail loud immediately, no retry.

This module owns those mechanics so the two call sites stay thin.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
from collections.abc import Awaitable, Callable

from opentelemetry import trace
from pydantic import BaseModel, ValidationError

from app.core.exceptions import GenerationError

logger = logging.getLogger(__name__)
tracer = trace.get_tracer(__name__)


def _classify_finish_reason(finish_reason: object) -> str:
    """Return a human-readable label for a Gemini finish_reason value.

    Uses the enum's ``.value`` (e.g. ``"SAFETY"``, ``"MAX_TOKENS"``) rather than
    ``str()`` (``"FinishReason.SAFETY"``), so matching is exact and unambiguous.
    Falls back to ``str()`` for non-enum objects.
    """
    if finish_reason is None:
        return "unknown"
    value = getattr(finish_reason, "value", str(finish_reason)).upper()
    if value in {
        "SAFETY",
        "RECITATION",
        "BLOCKLIST",
        "PROHIBITED_CONTENT",
        "SPII",
        "IMAGE_SAFETY",
        "IMAGE_RECITATION",
        "IMAGE_PROHIBITED_CONTENT",
    }:
        return "safety_block"
    if value == "MAX_TOKENS":
        return "token_overflow"
    if value == "STOP":
        return "stop"
    return f"other({value})"


async def call_with_retry[T: BaseModel](
    *,
    request_fn: Callable[[], Awaitable[object]],
    schema_cls: type[T],
    label: str,
    max_retries: int = 2,
    base_delay: float = 2.0,
) -> T:
    """Execute a Gemini structured-output call with retry + fallback parse.

    :param request_fn: Zero-arg coroutine factory that performs the API call
        and returns the raw response object.
    :param schema_cls: Pydantic model the response should validate against.
    :param label: Short identifier used in logs / spans / errors.
    :param max_retries: Number of additional attempts after the initial try.
    :param base_delay: Base delay in seconds; doubles each retry.
    :returns: A validated instance of ``schema_cls``.
    :raises GenerationError: On safety block, token overflow, or exhaustion.
    """
    last_error: GenerationError | None = None

    for attempt in range(max_retries + 1):
        if attempt > 0:
            delay = base_delay * (2 ** (attempt - 1))
            logger.warning(
                "Retrying %s (attempt %d/%d) after %.1fs",
                label,
                attempt + 1,
                max_retries + 1,
                delay,
            )
            await asyncio.sleep(delay)

        with tracer.start_as_current_span(f"gemini.{label}") as span:
            span.set_attribute("llm.label", label)
            span.set_attribute("llm.attempt", attempt + 1)

            try:
                response = await request_fn()
            except Exception as e:
                span.set_attribute("llm.error", str(e))
                span.record_exception(e)
                last_error = GenerationError(f"Gemini {label} API error: {e}")
                logger.warning("Gemini API error for %s (attempt %d): %s", label, attempt + 1, e)
                continue

            finish_reason = None
            with contextlib.suppress(AttributeError, IndexError):
                finish_reason = response.candidates[0].finish_reason  # type: ignore[union-attr]
            finish_label = _classify_finish_reason(finish_reason)
            span.set_attribute("llm.finish_reason", finish_label)

            # Usage telemetry — without these counters, MAX_TOKENS failures are
            # opaque: we can't tell if the model emitted huge blocks or huge
            # thinking. Log per attempt; attach to span for traces.
            usage = getattr(response, "usage_metadata", None)
            prompt_tok = getattr(usage, "prompt_token_count", None)
            cand_tok = getattr(usage, "candidates_token_count", None)
            thought_tok = getattr(usage, "thoughts_token_count", None)
            total_tok = getattr(usage, "total_token_count", None)
            if usage is not None:
                span.set_attribute("llm.usage.prompt_tokens", prompt_tok or 0)
                span.set_attribute("llm.usage.candidate_tokens", cand_tok or 0)
                span.set_attribute("llm.usage.thought_tokens", thought_tok or 0)
                span.set_attribute("llm.usage.total_tokens", total_tok or 0)
                logger.info(
                    "Gemini usage for %s (attempt %d, finish=%s): prompt=%s candidate=%s thought=%s total=%s",
                    label,
                    attempt + 1,
                    finish_label,
                    prompt_tok,
                    cand_tok,
                    thought_tok,
                    total_tok,
                )

            parsed = getattr(response, "parsed", None)

            if parsed:
                if not isinstance(parsed, schema_cls):
                    raise GenerationError(f"Gemini returned an unexpected response shape for {label}")
                span.set_attribute("llm.parsed", True)
                return parsed

            raw_text = getattr(response, "text", None) or ""
            span.set_attribute("llm.parsed", False)
            span.set_attribute("llm.raw_text_preview", raw_text[:1000])
            logger.warning(
                "Gemini returned unparsed response for %s (attempt %d, finish_reason=%s, text_preview=%r)",
                label,
                attempt + 1,
                finish_label,
                raw_text[:500],
            )

            if finish_label == "safety_block":
                raise GenerationError(
                    f"Gemini blocked {label} due to safety filters (finish_reason={finish_reason})"
                )
            if finish_label == "token_overflow":
                raise GenerationError(f"Gemini hit token limit for {label} — output may be too large")

            if raw_text:
                try:
                    fallback = schema_cls.model_validate_json(raw_text)
                    span.set_attribute("llm.fallback_parse", True)
                    logger.info("Fallback JSON parse succeeded for %s", label)
                    return fallback
                except (ValidationError, ValueError) as parse_err:
                    span.set_attribute("llm.fallback_parse", False)
                    logger.warning("Fallback JSON parse failed for %s: %s", label, parse_err)
                    last_error = GenerationError(
                        f"Schema validation failure for {label} (finish_reason={finish_label}): {parse_err}"
                    )
            else:
                last_error = GenerationError(
                    f"Empty response from Gemini for {label} (finish_reason={finish_label})"
                )

    if last_error is None:
        attempts = max_retries + 1
        raise GenerationError(f"Gemini {label} failed after {attempts} attempts")
    raise last_error
