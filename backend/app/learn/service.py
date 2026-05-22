from __future__ import annotations

import json
import logging
from collections.abc import AsyncGenerator

from openai import AsyncOpenAI

from app.core.config import settings
from app.learn.prompts import build_system_prompt
from app.learn.schemas import IntakeChatRequest

logger = logging.getLogger(__name__)


# OpenAI tool the intake model calls when the topic, goal, and level are clear
# enough to plan a study. Replaces the previous text-marker approach
# (`[[READY_TO_GENERATE]]`) — using a structured tool call eliminates the
# buffer-shaving needed to hide a marker mid-stream and gives us a typed
# `scope_summary` payload to forward to the planner.
SIGNAL_TOOL: dict = {
    "type": "function",
    "function": {
        "name": "signal_ready_to_plan",
        "description": (
            "Call as soon as the transcript contains the topic and the "
            "student's level. Goal defaults to conceptual understanding — do "
            "not wait for an explicit goal unless it would change the plan. "
            "First viable signals are enough. Do NOT call in the same turn "
            "that asks a clarifying question."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "scope_summary": {
                    "type": "string",
                    "description": (
                        "One-sentence summary of what the student wants to learn (topic + goal + level)."
                    ),
                },
            },
            "required": ["scope_summary"],
            "additionalProperties": False,
        },
    },
}


def _token_event(text: str) -> dict:
    return {
        "event": "token",
        "data": json.dumps({"text": text}),
    }


async def stream_intake_response(
    request: IntakeChatRequest,
) -> AsyncGenerator[dict, None]:
    system_prompt = build_system_prompt(request.language)
    messages = [
        {"role": "system", "content": system_prompt},
        *[{"role": m.role, "content": m.content} for m in request.history],
        {"role": "user", "content": request.message},
    ]

    try:
        client = AsyncOpenAI(api_key=settings.OPENAI_API_KEY)
        stream = await client.chat.completions.create(
            model=settings.CHAT_MODEL,
            messages=messages,
            tools=[SIGNAL_TOOL],
            tool_choice="auto",
            temperature=settings.CHAT_TEMPERATURE,
            stream=True,
        )

        # Tool-call argument deltas arrive interleaved with content deltas. We
        # accumulate the JSON arguments string and parse once at end-of-stream.
        tool_args_buffer = ""
        tool_called = False

        async for chunk in stream:
            if not chunk.choices:
                continue
            delta = chunk.choices[0].delta

            if delta.content:
                yield _token_event(delta.content)

            if delta.tool_calls:
                for tc in delta.tool_calls:
                    fn = getattr(tc, "function", None)
                    if fn is None:
                        continue
                    if fn.name == "signal_ready_to_plan":
                        tool_called = True
                    if fn.arguments:
                        tool_args_buffer += fn.arguments
                        # The presence of arg deltas implies a tool call even
                        # if the name landed on a different chunk.
                        tool_called = True

        scope_summary = ""
        if tool_called and tool_args_buffer:
            try:
                args = json.loads(tool_args_buffer)
                scope_summary = str(args.get("scope_summary", ""))
            except json.JSONDecodeError:
                logger.warning(
                    "Could not parse signal_ready_to_plan arguments: %r",
                    tool_args_buffer,
                )

        if tool_called:
            yield {
                "event": "ready",
                "data": json.dumps({"scope_summary": scope_summary}),
            }

        yield {"event": "done", "data": json.dumps({"ready": tool_called})}

    except Exception as e:
        logger.exception("Intake chat streaming failed")
        yield {
            "event": "error",
            "data": json.dumps({"message": str(e)}),
        }
