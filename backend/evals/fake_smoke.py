from time import perf_counter
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.canvas.models import CanvasBlock
from app.core.models import User
from app.core.wake_channel import InMemoryStudyEventBus
from app.runs.executor import FakeRunExecutor
from app.runs.lifecycle import RunLifecycle
from app.runs.live_chat import LiveChatHub
from app.runs.models import Run, RunEvent
from app.runs.schemas import SendMessageCommand
from app.runs.tasks import RunControl
from app.studies.models import StudyMessage
from evals.teaching import SmokeOutput, SmokeTurn, TeachingInput


async def run_fake_study(
    inputs: TeachingInput, session_factory: async_sessionmaker[AsyncSession]
) -> SmokeOutput:
    if inputs.source_text is not None or inputs.plan_goal is not None:
        raise ValueError("fake smoke does not implement source or plan fixtures")

    async with session_factory() as session:
        user = User()
        session.add(user)
        await session.commit()
        user_id = user.id

    lifecycle = RunLifecycle(
        session_factory=session_factory,
        wake_channel=InMemoryStudyEventBus(),
        live_chat=LiveChatHub(),
    )
    created = await lifecycle.create_study(user_id=user_id, message=inputs.turns[0])
    executor = FakeRunExecutor(delay_seconds=0)
    turns: list[SmokeTurn] = []
    for index, learner in enumerate(inputs.turns):
        run_id = created.run_id
        if index:
            submitted = await lifecycle.send_message(
                user_id=user_id,
                study_id=created.study_id,
                command=SendMessageCommand(content=learner, client_message_id=uuid4()),
            )
            run_id = submitted.receipt.run_id
        started = perf_counter()
        await lifecycle.execute_run(run_id, RunControl(), executor)
        duration = perf_counter() - started
        async with session_factory() as session:
            run = await session.get(Run, run_id)
            assistant = await session.scalar(
                select(StudyMessage.content).where(
                    StudyMessage.run_id == run_id, StudyMessage.role == "assistant"
                )
            )
            tool_events = (
                await session.scalars(
                    select(RunEvent)
                    .where(RunEvent.run_id == run_id, RunEvent.kind == "tool.activity")
                    .order_by(RunEvent.event_seq)
                )
            ).all()
            assert run is not None
            retry_parts = sum(
                part.get("part_kind") == "retry-prompt"
                for message in run.model_messages
                for part in message.get("parts", [])
            )
            turns.append(
                SmokeTurn(
                    learner=learner,
                    assistant=assistant,
                    status=run.status,
                    usage=run.usage,
                    tutor_tool_events=tuple(str(event.payload["tool_name"]) for event in tool_events),
                    tutor_retry_parts=retry_parts,
                    execute_run_seconds=duration,
                )
            )

    async with session_factory() as session:
        blocks = (
            await session.scalars(
                select(CanvasBlock)
                .where(CanvasBlock.study_id == created.study_id)
                .order_by(CanvasBlock.position)
            )
        ).all()
        canvas = tuple(
            {"type": block.type, "status": block.status, "payload": block.payload} for block in blocks
        )
    return SmokeOutput(model="FunctionModel", turns=tuple(turns), canvas=canvas)
