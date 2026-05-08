from __future__ import annotations

import json
import logging
from collections.abc import AsyncGenerator

from openai import AsyncOpenAI

from app.core.config import settings
from app.learn.prompts import build_system_prompt
from app.learn.schemas import IntakeChatRequest

logger = logging.getLogger(__name__)

READY_MARKER = "[[READY_TO_GENERATE]]"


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
            temperature=settings.CHAT_TEMPERATURE,
            stream=True,
        )

        ready_to_generate = False
        pending = ""

        async for chunk in stream:
            delta = chunk.choices[0].delta if chunk.choices else None
            if delta and delta.content:
                pending += delta.content

                marker_idx = pending.find(READY_MARKER)
                if marker_idx >= 0:
                    before = pending[:marker_idx]
                    after = pending[marker_idx + len(READY_MARKER) :]
                    if before:
                        yield _token_event(before)
                    pending = after
                    ready_to_generate = True

                if ready_to_generate:
                    if pending:
                        yield _token_event(pending)
                        pending = ""
                    continue

                safe_len = max(0, len(pending) - len(READY_MARKER))
                if safe_len:
                    yield _token_event(pending[:safe_len])
                    pending = pending[safe_len:]

        marker_idx = pending.find(READY_MARKER)
        if marker_idx >= 0:
            before = pending[:marker_idx]
            after = pending[marker_idx + len(READY_MARKER) :]
            if before:
                yield _token_event(before)
            if after:
                yield _token_event(after)
            ready_to_generate = True
        elif pending:
            yield _token_event(pending)

        if ready_to_generate:
            yield {"event": "ready", "data": json.dumps({})}

        yield {"event": "done", "data": json.dumps({"ready": ready_to_generate})}

    except Exception as e:
        logger.exception("Intake chat streaming failed")
        yield {
            "event": "error",
            "data": json.dumps({"message": str(e)}),
        }
