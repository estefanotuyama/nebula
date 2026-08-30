import asyncio
from collections.abc import Callable, Coroutine
from dataclasses import dataclass, field
from uuid import UUID

import logfire

from app.core.logfire import safe_exception_attributes


@dataclass
class RunControl:
    cancel_requested: asyncio.Event = field(default_factory=asyncio.Event)
    shutdown_requested: asyncio.Event = field(default_factory=asyncio.Event)


RunTask = Callable[[UUID, RunControl], Coroutine[object, object, None]]
InterruptRuns = Callable[[set[UUID]], Coroutine[object, object, None]]


class TaskRegistry:
    def __init__(
        self,
        execute: RunTask,
        interrupt_runs: InterruptRuns,
        *,
        task_kind: str,
        shutdown_grace_seconds: float,
    ) -> None:
        self._execute = execute
        self._interrupt_runs = interrupt_runs
        self._task_kind = task_kind
        self._shutdown_grace_seconds = shutdown_grace_seconds
        self._tasks: dict[UUID, asyncio.Task[None]] = {}
        self._controls: dict[UUID, RunControl] = {}
        self._shutting_down = False

    @property
    def run_ids(self) -> frozenset[UUID]:
        return frozenset(self._tasks)

    def start(self, run_id: UUID) -> None:
        if self._shutting_down or run_id in self._tasks:
            return
        control = RunControl()
        task = asyncio.create_task(
            self._execute(run_id, control),
            name=f"{self._task_kind}:{run_id}",
        )
        self._controls[run_id] = control
        self._tasks[run_id] = task
        task.add_done_callback(
            lambda completed, owned_run_id=run_id: self._task_done(owned_run_id, completed)
        )

    def request_cancel(self, run_id: UUID) -> None:
        control = self._controls.get(run_id)
        if control is not None:
            control.cancel_requested.set()

    async def shutdown(self) -> None:
        self._shutting_down = True
        if not self._tasks:
            return
        task_snapshot = dict(self._tasks)
        for run_id in task_snapshot:
            self._controls[run_id].shutdown_requested.set()

        _, pending = await asyncio.wait(
            task_snapshot.values(),
            timeout=self._shutdown_grace_seconds,
        )
        if not pending:
            return

        interrupted_ids = {run_id for run_id, task in task_snapshot.items() if task in pending}
        for task in pending:
            task.cancel()
        await asyncio.gather(*pending, return_exceptions=True)
        await self._interrupt_runs(interrupted_ids)

    def _task_done(self, run_id: UUID, task: asyncio.Task[None]) -> None:
        self._tasks.pop(run_id, None)
        self._controls.pop(run_id, None)
        if task.cancelled():
            return
        exception = task.exception()
        if exception is not None:
            logfire.error(
                "Detached task failed",
                task_kind=self._task_kind,
                task_id=str(run_id),
                **safe_exception_attributes(exception),
            )
