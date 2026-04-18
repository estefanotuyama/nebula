from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from sse_starlette.sse import EventSourceResponse

from app.chat.schemas import ChatRequest
from app.chat.service import stream_chat_response
from app.core.database import get_db

router = APIRouter()


@router.post("/{study_id}/chat")
async def chat(
    study_id: uuid.UUID,
    body: ChatRequest,
    db: AsyncSession = Depends(get_db),
):
    return EventSourceResponse(stream_chat_response(study_id, body, db))
