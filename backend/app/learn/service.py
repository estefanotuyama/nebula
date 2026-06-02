from __future__ import annotations

import json
import logging
from collections.abc import AsyncGenerator
from dataclasses import dataclass

from pydantic_ai import Agent, RunContext
from pydantic_ai.models.openai import OpenAIChatModel
from pydantic_ai.providers.openai import OpenAIProvider

from app.core.config import settings
from app.core.exceptions import GenerationError
from app.core.llm_history import history_to_messages
from app.learn.prompts import build_system_prompt
from app.learn.schemas import IntakeChatRequest

logger = logging.getLogger(__name__)


@dataclass
class _IntakeState:
    """Mutable per-run state.

    ``language`` is read by the instructions decorator. ``ready_scope`` is
    written by the ``signal_ready_to_plan`` tool when the model decides the
    scope is settled; the streaming loop reads it after ``run_stream``
    completes to emit the SSE ``ready`` event.
    """

    language: str
    ready_scope: str | None = None


def _build_intake_agent() -> Agent[_IntakeState, str]:
    if not settings.OPENAI_API_KEY:
        raise GenerationError("OPENAI_API_KEY not configured")

    model = OpenAIChatModel(
        settings.CHAT_MODEL,
        provider=OpenAIProvider(api_key=settings.OPENAI_API_KEY),
    )
    agent: Agent[_IntakeState, str] = Agent(
        model,
        output_type=str,
        deps_type=_IntakeState,
        name="intake",
        model_settings={"temperature": settings.CHAT_TEMPERATURE},
    )

    @agent.instructions
    def _system_prompt(ctx: RunContext[_IntakeState]) -> str:
        return build_system_prompt(ctx.deps.language)

    @agent.tool
    def signal_ready_to_plan(ctx: RunContext[_IntakeState], scope_summary: str) -> str:
        """Call this tool as soon as the transcript contains the topic and the
        student's level. Goal defaults to conceptual understanding — do not
        wait for an explicit goal unless it would change the plan. First
        viable signals are enough. Do NOT call in the same turn that asks a
        clarifying question.

        :param scope_summary: One-sentence summary of what the student wants
            to learn (topic + goal + level).
        """
        ctx.deps.ready_scope = scope_summary
        return "Acknowledged."

    return agent


# Module-level singleton — one httpx pool, one Agent. Per-request language
# flows through ``deps`` into the ``@agent.instructions`` decorator. Lazily
# built so import succeeds without the API key.
_agent: Agent[_IntakeState, str] | None = None


def _get_agent() -> Agent[_IntakeState, str]:
    global _agent
    if _agent is None:
        _agent = _build_intake_agent()
    return _agent


def _token_event(text: str) -> dict:
    return {"event": "token", "data": json.dumps({"text": text})}


async def stream_intake_response(
    request: IntakeChatRequest,
) -> AsyncGenerator[dict, None]:
    history = history_to_messages(request.history)
    state = _IntakeState(language=request.language)

    try:
        agent = _get_agent()
        async with agent.run_stream(request.message, deps=state, message_history=history) as run:
            async for delta in run.stream_text(delta=True, debounce_by=None):
                yield _token_event(delta)

        if state.ready_scope is not None:
            yield {
                "event": "ready",
                "data": json.dumps({"scope_summary": state.ready_scope}),
            }
            yield {"event": "done", "data": json.dumps({"ready": True})}
        else:
            yield {"event": "done", "data": json.dumps({"ready": False})}

    except Exception:
        # Internal detail goes to logs only — never to the SSE channel.
        logger.exception("Intake chat streaming failed")
        yield {
            "event": "error",
            "data": json.dumps({"message": GenerationError.GENERIC_USER_MESSAGE}),
        }
