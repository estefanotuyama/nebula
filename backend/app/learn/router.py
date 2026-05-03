from __future__ import annotations

from fastapi import APIRouter
from sse_starlette.sse import EventSourceResponse

from app.learn.schemas import IntakeChatRequest
from app.learn.service import stream_intake_response

router = APIRouter()


@router.post("/chat")
async def chat(body: IntakeChatRequest):
    return EventSourceResponse(stream_intake_response(body))
