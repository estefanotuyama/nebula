from __future__ import annotations

from collections.abc import Sequence

from google import genai
from google.genai import types

from app.core.config import settings
from app.core.exceptions import GenerationError
from app.core.llm_retry import call_with_retry
from app.learn.planner_prompts import (
    build_planner_system_prompt,
    build_planner_user_message,
)
from app.learn.schemas import IntakeChatMessage, StudyOutline


def _planner_config(language: str) -> types.GenerateContentConfig:
    thinking_config = None
    if settings.GEMINI_PLANNER_THINKING_BUDGET >= 0:
        thinking_config = types.ThinkingConfig(
            thinking_budget=settings.GEMINI_PLANNER_THINKING_BUDGET,
            include_thoughts=False,
        )

    return types.GenerateContentConfig(
        temperature=settings.GEMINI_TEMPERATURE,
        max_output_tokens=settings.GEMINI_MAX_OUTPUT_TOKENS,
        thinking_config=thinking_config,
        response_mime_type="application/json",
        response_schema=StudyOutline,
        system_instruction=build_planner_system_prompt(language),
    )


async def plan_study(
    transcript: Sequence[IntakeChatMessage],
    language: str,
    feedback: str | None = None,
) -> StudyOutline:
    """Plan a study from an intake transcript using Gemini.

    Wraps the call in shared retry + fallback-parse logic so a transient API
    error or an unparsed response gets a second chance before failing.

    :param transcript: Intake chat messages.
    :param language: Output language for user-facing outline text.
    :param feedback: Optional revision instruction from the student.
    :returns: Structured StudyOutline.
    :raises GenerationError: If API key missing or planning fails after retries.
    """
    if not settings.GEMINI_API_KEY:
        raise GenerationError("GEMINI_API_KEY not configured")

    if not transcript:
        raise GenerationError("Cannot plan a study from an empty transcript")

    client = genai.Client(api_key=settings.GEMINI_API_KEY)
    user_message = build_planner_user_message(transcript, feedback)
    config = _planner_config(language)

    async def _request() -> object:
        return await client.aio.models.generate_content(
            model=settings.GEMINI_MODEL,
            contents=[types.Part(text=user_message)],
            config=config,
        )

    return await call_with_retry(
        request_fn=_request,
        schema_cls=StudyOutline,
        label="planner",
    )
