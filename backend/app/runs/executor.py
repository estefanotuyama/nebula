import asyncio
from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import Protocol
from uuid import UUID

from app.canvas.schemas import Block, CalloutBlock, HeadingBlock, KeyPoint, KeyPointsBlock


@dataclass(frozen=True)
class RunExecutionContext:
    run_id: UUID
    study_id: UUID
    user_message: str
    canvas_version: int


@dataclass(frozen=True)
class TextDelta:
    text: str


@dataclass(frozen=True)
class CanvasBatch:
    blocks: tuple[Block, ...]


RunOutput = TextDelta | CanvasBatch


class RunExecutor(Protocol):
    def stream(self, context: RunExecutionContext) -> AsyncIterator[RunOutput]: ...


class FakeRunExecutor:
    def __init__(self, *, delay_seconds: float = 0.02) -> None:
        self._delay_seconds = delay_seconds

    async def stream(self, context: RunExecutionContext) -> AsyncIterator[RunOutput]:
        del context
        for text in ("Let's build ", "a clear mental model ", "from the foundations up."):
            if self._delay_seconds:
                await asyncio.sleep(self._delay_seconds)
            yield TextDelta(text=text)
        yield CanvasBatch(
            blocks=(
                HeadingBlock(level=1, text="A clear starting point"),
                KeyPointsBlock(
                    title="What to keep in view",
                    items=(
                        KeyPoint(text="Start from the core idea."),
                        KeyPoint(text="Connect each detail to that idea."),
                    ),
                ),
                CalloutBlock(
                    variant="tip",
                    title="Learning move",
                    content="Pause after each section and explain it in your own words.",
                ),
            )
        )


class UnavailableRunExecutor:
    async def stream(self, context: RunExecutionContext) -> AsyncIterator[RunOutput]:
        del context
        if False:
            yield TextDelta(text="")
        raise RuntimeError("No run executor is configured; set FAKE_MODEL=1 for the Phase 3 executor")
