from typing import Annotated

from fastapi import APIRouter, Depends, Request

from app.core.dependencies import current_user
from app.core.models import User
from app.memory.schemas import MemoryUndoReceipt
from app.runs.runtime import RunRuntime

router = APIRouter(prefix="/memory", tags=["memory"])
CurrentUser = Annotated[User, Depends(current_user)]


def _runtime(request: Request) -> RunRuntime:
    return request.app.state.runtime


@router.post("/events/{event_id}/undo", response_model=MemoryUndoReceipt)
async def undo_memory_event(request: Request, user: CurrentUser, event_id: int) -> MemoryUndoReceipt:
    return await _runtime(request).undo_memory_event(user_id=user.id, event_id=event_id)
