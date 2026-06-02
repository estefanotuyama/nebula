from __future__ import annotations

import json
import logging
import uuid
from collections.abc import AsyncGenerator
from dataclasses import dataclass

from pydantic import BaseModel
from pydantic_ai import Agent, RunContext
from pydantic_ai.models.openai import OpenAIChatModel
from pydantic_ai.providers.openai import OpenAIProvider
from sqlalchemy import func, select
from sqlalchemy import update as sa_update
from sqlalchemy.ext.asyncio import AsyncSession

from app.chat.models import ChatSession
from app.chat.prompts import build_system_prompt
from app.chat.schemas import (
    ChatBlockContext,
    ChatRequest,
    ChatSessionCreate,
    ChatSessionResponse,
    ChatSessionUpdate,
)
from app.core.config import settings
from app.core.exceptions import GenerationError, NotFoundError
from app.core.llm_history import history_to_messages
from app.studies.models import Study

logger = logging.getLogger(__name__)


def _find_block(blocks: list[dict], block_id: str) -> dict | None:
    for block in blocks:
        if block.get("id") == block_id:
            return block
    return None


def _format_block_type(block_type: str) -> str:
    return block_type.replace("_", " ")


def _default_title(block_context: ChatBlockContext | None) -> str:
    if block_context is None:
        return "Tutor"
    return f"About {_format_block_type(block_context.type)}"


def _dump_messages(messages: list) -> list[dict]:
    return [m.model_dump(mode="json") if isinstance(m, BaseModel) else dict(m) for m in messages]


async def _require_study(db: AsyncSession, study_id: uuid.UUID) -> Study:
    study = await db.get(Study, study_id)
    if study is None:
        raise NotFoundError("Study", str(study_id))
    return study


async def _require_chat_session(
    db: AsyncSession,
    study_id: uuid.UUID,
    session_id: uuid.UUID,
) -> ChatSession:
    stmt = select(ChatSession).where(
        ChatSession.id == session_id,
        ChatSession.study_id == study_id,
    )
    result = await db.execute(stmt)
    session = result.scalar_one_or_none()
    if session is None:
        raise NotFoundError("Chat session", str(session_id))
    return session


async def list_chat_sessions(
    db: AsyncSession,
    study_id: uuid.UUID,
) -> list[ChatSessionResponse]:
    await _require_study(db, study_id)

    stmt = (
        select(ChatSession)
        .where(ChatSession.study_id == study_id)
        .order_by(ChatSession.updated_at.desc(), ChatSession.created_at.desc())
    )
    result = await db.execute(stmt)
    return [ChatSessionResponse.model_validate(session) for session in result.scalars().all()]


async def create_chat_session(
    db: AsyncSession,
    study_id: uuid.UUID,
    data: ChatSessionCreate,
) -> ChatSessionResponse:
    await _require_study(db, study_id)

    block_context = data.block_context.model_dump(mode="json") if data.block_context is not None else None
    session = ChatSession(
        study_id=study_id,
        title=data.title.strip() if data.title else _default_title(data.block_context),
        block_context=block_context,
        messages=_dump_messages(data.messages),
    )
    db.add(session)
    await db.flush()
    await db.refresh(session)
    return ChatSessionResponse.model_validate(session)


async def update_chat_session(
    db: AsyncSession,
    study_id: uuid.UUID,
    session_id: uuid.UUID,
    data: ChatSessionUpdate,
) -> ChatSessionResponse:
    session = await _require_chat_session(db, study_id, session_id)

    updates: dict = {"updated_at": func.now()}
    if data.title is not None:
        updates["title"] = data.title.strip()
    if "block_context" in data.model_fields_set:
        updates["block_context"] = (
            data.block_context.model_dump(mode="json") if data.block_context is not None else None
        )
    if data.messages is not None:
        updates["messages"] = _dump_messages(data.messages)

    await db.execute(
        sa_update(ChatSession)
        .where(ChatSession.id == session_id)
        .values(**updates)
        .execution_options(synchronize_session=False)
    )
    await db.refresh(session)
    return ChatSessionResponse.model_validate(session)


async def delete_chat_session(
    db: AsyncSession,
    study_id: uuid.UUID,
    session_id: uuid.UUID,
) -> None:
    session = await _require_chat_session(db, study_id, session_id)
    await db.delete(session)


@dataclass
class _ChatDeps:
    """Per-request inputs the cached agent's instructions decorator reads."""

    title: str
    summary: str
    language: str
    blocks: list[dict]
    focus_block: dict | None


def _build_chat_agent() -> Agent[_ChatDeps, str]:
    if not settings.OPENAI_API_KEY:
        raise GenerationError("OPENAI_API_KEY not configured")

    model = OpenAIChatModel(
        settings.CHAT_MODEL,
        provider=OpenAIProvider(api_key=settings.OPENAI_API_KEY),
    )
    agent: Agent[_ChatDeps, str] = Agent(
        model,
        deps_type=_ChatDeps,
        name="chat",
        model_settings={"temperature": settings.CHAT_TEMPERATURE},
    )

    @agent.instructions
    def _system_prompt(ctx: RunContext[_ChatDeps]) -> str:
        return build_system_prompt(
            title=ctx.deps.title,
            summary=ctx.deps.summary,
            language=ctx.deps.language,
            blocks=ctx.deps.blocks,
            focus_block=ctx.deps.focus_block,
        )

    return agent


# Module-level singleton — one httpx pool, one Agent. Per-request bits flow
# through ``deps`` into the ``@agent.instructions`` decorator above. Lazily
# built so import succeeds without the API key.
_agent: Agent[_ChatDeps, str] | None = None


def _get_agent() -> Agent[_ChatDeps, str]:
    global _agent
    if _agent is None:
        _agent = _build_chat_agent()
    return _agent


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

    deps = _ChatDeps(
        title=study.title or "Untitled Study",
        summary=study.summary or "",
        language=study.language,
        blocks=study.blocks,
        focus_block=focus_block,
    )
    history = history_to_messages(request.history)

    try:
        agent = _get_agent()
        async with agent.run_stream(request.message, deps=deps, message_history=history) as run:
            async for delta in run.stream_text(delta=True):
                yield {
                    "event": "token",
                    "data": json.dumps({"text": delta}),
                }
        yield {"event": "done", "data": json.dumps({})}

    except Exception:
        # Internal detail goes to logs only — never to the SSE channel.
        logger.exception("Chat streaming failed for study %s", study_id)
        yield {
            "event": "error",
            "data": json.dumps({"message": GenerationError.GENERIC_USER_MESSAGE}),
        }
