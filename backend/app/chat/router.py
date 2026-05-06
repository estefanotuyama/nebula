from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from sse_starlette.sse import EventSourceResponse

from app.chat import service
from app.chat.schemas import (
    ChatRequest,
    ChatSessionCreate,
    ChatSessionResponse,
    ChatSessionUpdate,
)
from app.core.database import get_db

router = APIRouter()


@router.get("/{study_id}/chat-sessions", response_model=list[ChatSessionResponse])
async def list_chat_sessions(
    study_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
) -> list[ChatSessionResponse]:
    return await service.list_chat_sessions(db, study_id)


@router.post(
    "/{study_id}/chat-sessions",
    response_model=ChatSessionResponse,
    status_code=201,
)
async def create_chat_session(
    study_id: uuid.UUID,
    body: ChatSessionCreate,
    db: AsyncSession = Depends(get_db),
) -> ChatSessionResponse:
    return await service.create_chat_session(db, study_id, body)


@router.patch(
    "/{study_id}/chat-sessions/{session_id}",
    response_model=ChatSessionResponse,
)
async def update_chat_session(
    study_id: uuid.UUID,
    session_id: uuid.UUID,
    body: ChatSessionUpdate,
    db: AsyncSession = Depends(get_db),
) -> ChatSessionResponse:
    return await service.update_chat_session(db, study_id, session_id, body)


@router.delete("/{study_id}/chat-sessions/{session_id}", status_code=204)
async def delete_chat_session(
    study_id: uuid.UUID,
    session_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
) -> None:
    await service.delete_chat_session(db, study_id, session_id)


@router.post("/{study_id}/chat")
async def chat(
    study_id: uuid.UUID,
    body: ChatRequest,
    db: AsyncSession = Depends(get_db),
):
    return EventSourceResponse(service.stream_chat_response(study_id, body, db))
