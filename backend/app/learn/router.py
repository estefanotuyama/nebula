from __future__ import annotations

from fastapi import APIRouter
from sse_starlette.sse import EventSourceResponse

from app.learn.planner import plan_study
from app.learn.schemas import IntakeChatRequest, StudyOutline, StudyPlanRequest
from app.learn.service import stream_intake_response

router = APIRouter()


@router.post("/chat")
async def chat(body: IntakeChatRequest):
    return EventSourceResponse(stream_intake_response(body))


@router.post("/plan", response_model=StudyOutline)
async def plan(body: StudyPlanRequest) -> StudyOutline:
    return await plan_study(body.transcript, body.language, body.feedback)
