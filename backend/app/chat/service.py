from __future__ import annotations

import json
import logging
import uuid
from collections.abc import AsyncGenerator

from openai import AsyncOpenAI
from sqlalchemy.ext.asyncio import AsyncSession

from app.chat.prompts import build_system_prompt
from app.chat.schemas import ChatRequest
from app.core.config import settings
from app.studies.models import Study

logger = logging.getLogger(__name__)


def _find_block(blocks: list[dict], block_id: str) -> dict | None:
    for block in blocks:
        if block.get("id") == block_id:
            return block
    return None


async def stream_chat_response(
    study_id: uuid.UUID,
    request: ChatRequest,
    session: AsyncSession,
) -> AsyncGenerator[dict, None]:
    study = await session.get(Study, study_id)
    if study is None:
        yield {
            "event": "error",
            "data": json.dumps({"message": "Study not found"}),
        }
        return

    if study.status != "ready" or study.blocks is None:
        yield {
            "event": "error",
            "data": json.dumps({"message": "Study is not ready yet"}),
        }
        return

    focus_block = None
    if request.block_id:
        focus_block = _find_block(study.blocks, request.block_id)

    system_prompt = build_system_prompt(
        title=study.title or "Untitled Study",
        summary=study.summary or "",
        language=study.language,
        blocks=study.blocks,
        focus_block=focus_block,
    )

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

        async for chunk in stream:
            delta = chunk.choices[0].delta if chunk.choices else None
            if delta and delta.content:
                yield {
                    "event": "token",
                    "data": json.dumps({"text": delta.content}),
                }

        yield {"event": "done", "data": json.dumps({})}

    except Exception as e:
        logger.exception("Chat streaming failed for study %s", study_id)
        yield {
            "event": "error",
            "data": json.dumps({"message": str(e)}),
        }
