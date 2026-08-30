import asyncio
from collections.abc import AsyncIterator
from typing import Annotated
from uuid import UUID

import logfire
from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import StreamingResponse

from app.core.dependencies import current_user
from app.core.logfire import safe_exception_attributes
from app.core.models import User
from app.runs.events import StreamErrorEvent, StreamErrorPayload, encode_sse
from app.runs.runtime import RunRuntime
from app.runs.schemas import CancelRunReceipt

router = APIRouter(tags=["runs"])
CurrentUser = Annotated[User, Depends(current_user)]


def _runtime(request: Request) -> RunRuntime:
    return request.app.state.runtime


@router.get("/studies/{study_id}/events")
async def study_events(
    request: Request,
    user: CurrentUser,
    study_id: UUID,
    after: Annotated[int, Query(ge=0)],
) -> StreamingResponse:
    runtime = _runtime(request)
    await runtime.ensure_study_access(user_id=user.id, study_id=study_id)

    async def body() -> AsyncIterator[str]:
        try:
            async for event in runtime.streamer.events(study_id, after):
                yield encode_sse(event)
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            logfire.error(
                "Study event stream failed",
                study_id=str(study_id),
                **safe_exception_attributes(exc),
            )
            yield encode_sse(
                StreamErrorEvent(
                    payload=StreamErrorPayload(
                        code="stream_failed",
                        message="The study stream stopped unexpectedly.",
                        retryable=True,
                    )
                )
            )

    return StreamingResponse(
        body(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.post("/runs/{run_id}/cancel", response_model=CancelRunReceipt)
async def cancel_run(request: Request, user: CurrentUser, run_id: UUID) -> CancelRunReceipt:
    return await _runtime(request).cancel_run(user_id=user.id, run_id=run_id)
