from datetime import UTC, datetime
from uuid import UUID, uuid4

import pytest
from pydantic_ai.messages import SystemPromptPart
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.agents.deps import AgentServices, CancellationToken
from app.canvas.models import CanvasBlock
from app.core.exceptions import InteractionAlreadyRecordedError, StaleBlockRevisionError
from app.core.models import User
from app.core.wake_channel import InMemoryStudyEventBus, StudyWakeChannel
from app.runs.executor import (
    RunExecutionContext,
    RunExecutionResult,
    RunPhaseSink,
    TextSink,
    ToolActivitySink,
)
from app.runs.lifecycle import RunLifecycle
from app.runs.live_chat import LiveChatHub
from app.runs.models import InteractionEvent, Run, RunEvent
from app.runs.schemas import (
    PredictRevealFlipCommand,
    PredictRevealFlipPayload,
    QuizAnswerCommand,
    QuizAnswerPayload,
    SendMessageCommand,
)
from app.runs.tasks import RunControl
from app.studies.models import Study, StudyMessage
from app.studies.service import get_study_restore


class TextOnlyExecutor:
    async def execute(
        self,
        context: RunExecutionContext,
        *,
        services: AgentServices,
        event_emitter: StudyWakeChannel,
        cancellation: CancellationToken,
        text_sink: TextSink,
        tool_activity_sink: ToolActivitySink,
        phase_sink: RunPhaseSink,
    ) -> RunExecutionResult:
        del context, services, event_emitter, cancellation, tool_activity_sink, phase_sink
        await text_sink("Recorded")
        return RunExecutionResult(assistant_text="Recorded", model_messages=[], usage={})


def session_factory(db_session: AsyncSession) -> async_sessionmaker[AsyncSession]:
    bind = db_session.bind
    assert bind is not None
    return async_sessionmaker(bind, expire_on_commit=False)


async def seed_study(
    session: AsyncSession,
    *,
    active: bool = False,
) -> tuple[UUID, UUID, UUID, UUID]:
    now = datetime.now(UTC)
    user = User()
    session.add(user)
    await session.flush()
    study = Study(
        user_id=user.id,
        title="Interactions",
        language="en",
        canvas_version=0,
        last_activity_at=now,
    )
    session.add(study)
    await session.flush()
    quiz = CanvasBlock(
        study_id=study.id,
        position=0,
        type="quiz",
        revision=1,
        status="active",
        semantic_label="Mutex quiz",
        payload={
            "question": "Which lock has one owner?",
            "quiz_type": "multiple_choice",
            "options": ["Mutex", "Semaphore"],
            "correct_answer": "Mutex",
            "explanation": "A mutex has one owner at a time.",
        },
    )
    session.add(quiz)
    await session.flush()
    if active:
        run = Run(
            study_id=study.id,
            run_seq=1,
            trigger="message",
            status="running",
            client_message_id=uuid4(),
            model_messages=[],
            schema_version=1,
            started_at=now,
        )
        session.add(run)
        await session.flush()
        session.add(
            StudyMessage(
                study_id=study.id,
                seq=1,
                run_id=run.id,
                role="user",
                content="Teach me locks",
            )
        )
        active_run_id = run.id
    else:
        active_run_id = uuid4()
    user_id = user.id
    study_id = study.id
    quiz_id = quiz.id
    await session.commit()
    return user_id, study_id, quiz_id, active_run_id


async def test_interaction_event_idempotency_returns_the_original_receipt(
    db_session: AsyncSession,
) -> None:
    user_id, study_id, quiz_id, _ = await seed_study(db_session)
    lifecycle = RunLifecycle(
        session_factory=session_factory(db_session),
        wake_channel=InMemoryStudyEventBus(),
        live_chat=LiveChatHub(),
    )
    command = QuizAnswerCommand(
        event_id=uuid4(),
        block_id=quiz_id,
        block_revision=1,
        kind="quiz_answer",
        payload=QuizAnswerPayload(answer="Mutex"),
    )

    first = await lifecycle.submit_interaction(
        user_id=user_id,
        study_id=study_id,
        command=command,
    )
    retry = await lifecycle.submit_interaction(
        user_id=user_id,
        study_id=study_id,
        command=command,
    )

    assert first.receipt == retry.receipt
    async with session_factory(db_session)() as session:
        count = await session.scalar(
            select(func.count())
            .select_from(InteractionEvent)
            .where(InteractionEvent.event_id == command.event_id)
        )
        assert count == 1


async def test_stale_interaction_revision_is_a_typed_rejection(db_session: AsyncSession) -> None:
    user_id, study_id, quiz_id, _ = await seed_study(db_session)
    factory = session_factory(db_session)
    async with factory() as session, session.begin():
        quiz = await session.get(CanvasBlock, quiz_id)
        assert quiz is not None
        quiz.revision = 2
    lifecycle = RunLifecycle(
        session_factory=factory,
        wake_channel=InMemoryStudyEventBus(),
        live_chat=LiveChatHub(),
    )

    with pytest.raises(StaleBlockRevisionError, match="block_revision"):
        await lifecycle.submit_interaction(
            user_id=user_id,
            study_id=study_id,
            command=QuizAnswerCommand(
                event_id=uuid4(),
                block_id=quiz_id,
                block_revision=1,
                kind="quiz_answer",
                payload=QuizAnswerPayload(answer="Mutex"),
            ),
        )


async def test_second_closed_attempt_for_a_block_revision_is_rejected(
    db_session: AsyncSession,
) -> None:
    user_id, study_id, quiz_id, _ = await seed_study(db_session)
    lifecycle = RunLifecycle(
        session_factory=session_factory(db_session),
        wake_channel=InMemoryStudyEventBus(),
        live_chat=LiveChatHub(),
    )
    await lifecycle.submit_interaction(
        user_id=user_id,
        study_id=study_id,
        command=QuizAnswerCommand(
            event_id=uuid4(),
            block_id=quiz_id,
            block_revision=1,
            kind="quiz_answer",
            payload=QuizAnswerPayload(answer="Mutex"),
        ),
    )

    with pytest.raises(InteractionAlreadyRecordedError, match="already has"):
        await lifecycle.submit_interaction(
            user_id=user_id,
            study_id=study_id,
            command=QuizAnswerCommand(
                event_id=uuid4(),
                block_id=quiz_id,
                block_revision=1,
                kind="quiz_answer",
                payload=QuizAnswerPayload(answer="Semaphore"),
            ),
        )


async def test_open_quiz_answers_are_normal_pinned_messages_without_interaction_rows(
    db_session: AsyncSession,
) -> None:
    user_id, study_id, _, _ = await seed_study(db_session)
    factory = session_factory(db_session)
    async with factory() as session, session.begin():
        open_quiz = CanvasBlock(
            study_id=study_id,
            position=1,
            type="quiz",
            revision=1,
            status="active",
            semantic_label="Open lock quiz",
            payload={
                "question": "How would you protect a counter?",
                "quiz_type": "open",
            },
        )
        session.add(open_quiz)
        await session.flush()
        open_quiz_id = open_quiz.id
    lifecycle = RunLifecycle(
        session_factory=factory,
        wake_channel=InMemoryStudyEventBus(),
        live_chat=LiveChatHub(),
    )

    turn = await lifecycle.send_message(
        user_id=user_id,
        study_id=study_id,
        command=SendMessageCommand(
            content="I would use a mutex.",
            pinned_block_id=open_quiz_id,
            client_message_id=uuid4(),
        ),
    )

    async with factory() as session:
        run = await session.get(Run, turn.receipt.run_id)
        interaction_count = await session.scalar(select(func.count()).select_from(InteractionEvent))
        assert run is not None
        assert run.trigger == "message"
        assert interaction_count == 0


async def test_queued_interaction_is_claimed_for_the_next_run_and_consumed_on_completion(
    db_session: AsyncSession,
) -> None:
    user_id, study_id, quiz_id, _ = await seed_study(db_session)
    factory = session_factory(db_session)
    lifecycle = RunLifecycle(
        session_factory=factory,
        wake_channel=InMemoryStudyEventBus(),
        live_chat=LiveChatHub(),
    )
    submitted = await lifecycle.submit_interaction(
        user_id=user_id,
        study_id=study_id,
        command=QuizAnswerCommand(
            event_id=uuid4(),
            block_id=quiz_id,
            block_revision=1,
            kind="quiz_answer",
            payload=QuizAnswerPayload(answer="Mutex"),
        ),
    )
    turn = await lifecycle.send_message(
        user_id=user_id,
        study_id=study_id,
        command=SendMessageCommand(content="What is the next example?", client_message_id=uuid4()),
    )

    context = await lifecycle._execution_context(turn.receipt.run_id)

    assert context is not None
    assert [signal.event_id for signal in context.projection.snapshot.interaction_signals] == [
        submitted.receipt.event_id
    ]
    async with factory() as session:
        event = await session.get(InteractionEvent, submitted.receipt.event_id)
        assert event is not None
        assert event.claimed_by_run_id == turn.receipt.run_id
        assert event.consumed_at is None

    await lifecycle.execute_run(turn.receipt.run_id, RunControl(), TextOnlyExecutor())

    async with factory() as session:
        event = await session.get(InteractionEvent, submitted.receipt.event_id)
        assert event is not None
        assert event.consumed_at is not None


async def test_wrong_closed_quiz_does_not_start_an_immediate_run(
    db_session: AsyncSession,
) -> None:
    # FakeRunExecutor's first tutor call is compose_canvas, which appends a new chapter.
    # A miss must not take that path: Check already revealed the answer.
    user_id, study_id, quiz_id, _ = await seed_study(db_session)
    factory = session_factory(db_session)
    lifecycle = RunLifecycle(
        session_factory=factory,
        wake_channel=InMemoryStudyEventBus(),
        live_chat=LiveChatHub(),
    )
    submitted = await lifecycle.submit_interaction(
        user_id=user_id,
        study_id=study_id,
        command=QuizAnswerCommand(
            event_id=uuid4(),
            block_id=quiz_id,
            block_revision=1,
            kind="quiz_answer",
            payload=QuizAnswerPayload(answer="Semaphore"),
        ),
    )

    assert submitted.start_run_id is None
    assert submitted.cancel_run_id is None
    assert submitted.receipt.delivery == "queued"
    assert submitted.receipt.state["correct"] is False

    async with factory() as session:
        runs = list(await session.scalars(select(Run).where(Run.study_id == study_id)))
        assert runs == []
        event = await session.get(InteractionEvent, submitted.receipt.event_id)
        assert event is not None
        assert event.delivery == "queued"
        assert event.claimed_by_run_id is None
        assert event.consumed_at is None
        types = list(
            await session.scalars(
                select(CanvasBlock.type)
                .where(CanvasBlock.study_id == study_id)
                .order_by(CanvasBlock.position)
            )
        )
        assert types == ["quiz"]


async def test_wrong_closed_quiz_does_not_cancel_an_active_run(
    db_session: AsyncSession,
) -> None:
    user_id, study_id, quiz_id, active_run_id = await seed_study(db_session, active=True)
    factory = session_factory(db_session)
    lifecycle = RunLifecycle(
        session_factory=factory,
        wake_channel=InMemoryStudyEventBus(),
        live_chat=LiveChatHub(),
    )
    submitted = await lifecycle.submit_interaction(
        user_id=user_id,
        study_id=study_id,
        command=QuizAnswerCommand(
            event_id=uuid4(),
            block_id=quiz_id,
            block_revision=1,
            kind="quiz_answer",
            payload=QuizAnswerPayload(answer="Semaphore"),
        ),
    )

    assert submitted.start_run_id is None
    assert submitted.cancel_run_id is None
    assert submitted.receipt.delivery == "queued"

    async with factory() as session:
        active = await session.get(Run, active_run_id)
        assert active is not None
        assert active.status == "running"
        interaction_runs = list(
            await session.scalars(select(Run).where(Run.study_id == study_id, Run.trigger == "interaction"))
        )
        assert interaction_runs == []
        event = await session.get(InteractionEvent, submitted.receipt.event_id)
        assert event is not None
        assert event.claimed_by_run_id is None
        assert event.consumed_at is None


async def test_restore_projects_answered_quizzes_and_revealed_predictions(
    db_session: AsyncSession,
) -> None:
    user_id, study_id, quiz_id, _ = await seed_study(db_session)
    factory = session_factory(db_session)
    async with factory() as session, session.begin():
        prediction = CanvasBlock(
            study_id=study_id,
            position=1,
            type="predict_reveal",
            revision=1,
            status="active",
            semantic_label="Predict release",
            payload={"question": "What happens next?", "answer": "The lock releases."},
        )
        session.add(prediction)
        await session.flush()
        prediction_id = prediction.id
    lifecycle = RunLifecycle(
        session_factory=factory,
        wake_channel=InMemoryStudyEventBus(),
        live_chat=LiveChatHub(),
    )
    await lifecycle.submit_interaction(
        user_id=user_id,
        study_id=study_id,
        command=QuizAnswerCommand(
            event_id=uuid4(),
            block_id=quiz_id,
            block_revision=1,
            kind="quiz_answer",
            payload=QuizAnswerPayload(answer="Mutex"),
        ),
    )
    await lifecycle.submit_interaction(
        user_id=user_id,
        study_id=study_id,
        command=PredictRevealFlipCommand(
            event_id=uuid4(),
            block_id=prediction_id,
            block_revision=1,
            kind="predict_reveal_flip",
            payload=PredictRevealFlipPayload(),
        ),
    )

    restore = await get_study_restore(
        session_factory=factory,
        live_chat=LiveChatHub(),
        user_id=user_id,
        study_id=study_id,
    )

    assert {(item.block_id, item.kind) for item in restore.interactions} == {
        (quiz_id, "quiz_answer"),
        (prediction_id, "predict_reveal_flip"),
    }


async def test_pinned_block_payload_is_injected_only_for_its_message_turn(
    db_session: AsyncSession,
) -> None:
    user_id, study_id, quiz_id, _ = await seed_study(db_session)
    factory = session_factory(db_session)
    lifecycle = RunLifecycle(
        session_factory=factory,
        wake_channel=InMemoryStudyEventBus(),
        live_chat=LiveChatHub(),
    )
    pinned_turn = await lifecycle.send_message(
        user_id=user_id,
        study_id=study_id,
        command=SendMessageCommand(
            content="Explain this block",
            pinned_block_id=quiz_id,
            client_message_id=uuid4(),
        ),
    )
    pinned_context = await lifecycle._execution_context(pinned_turn.receipt.run_id)

    assert pinned_context is not None
    assert pinned_context.projection.snapshot.pinned_block is not None
    assert pinned_context.projection.snapshot.pinned_block.id == quiz_id
    assert pinned_context.projection.snapshot.pinned_block.payload["question"] == "Which lock has one owner?"

    await lifecycle.execute_run(pinned_turn.receipt.run_id, RunControl(), TextOnlyExecutor())
    unpinned_turn = await lifecycle.send_message(
        user_id=user_id,
        study_id=study_id,
        command=SendMessageCommand(
            content="Continue",
            client_message_id=uuid4(),
        ),
    )
    unpinned_context = await lifecycle._execution_context(unpinned_turn.receipt.run_id)

    assert unpinned_context is not None
    assert unpinned_context.projection.snapshot.pinned_block is None


def _system_prompt(context: RunExecutionContext) -> str:
    return "\n".join(
        part.content
        for message in context.projection.message_history
        for part in message.parts
        if isinstance(part, SystemPromptPart)
    )


async def test_a_wrong_answer_reaches_the_next_learner_turn(
    db_session: AsyncSession,
) -> None:
    user_id, study_id, quiz_id, _ = await seed_study(db_session)
    factory = session_factory(db_session)
    lifecycle = RunLifecycle(
        session_factory=factory,
        wake_channel=InMemoryStudyEventBus(),
        live_chat=LiveChatHub(),
    )
    submitted = await lifecycle.submit_interaction(
        user_id=user_id,
        study_id=study_id,
        command=QuizAnswerCommand(
            event_id=uuid4(),
            block_id=quiz_id,
            block_revision=1,
            kind="quiz_answer",
            payload=QuizAnswerPayload(answer="Semaphore"),
        ),
    )
    assert submitted.start_run_id is None, "a miss must not start a compose pass of its own"
    turn = await lifecycle.send_message(
        user_id=user_id,
        study_id=study_id,
        command=SendMessageCommand(content="Why was that wrong?", client_message_id=uuid4()),
    )
    context = await lifecycle._execution_context(turn.receipt.run_id)
    assert context is not None
    signals = context.projection.snapshot.interaction_signals

    assert [signal.event_id for signal in signals] == [submitted.receipt.event_id]
    assert [signal.state["correct"] for signal in signals] == [False]

    decisions = _system_prompt(context).split("<decisions>")[1].split("</decisions>")[0]
    assert "interaction signal" in decisions, "the field the run delivers is named nowhere"
    assert "correct: false" in decisions, "the repair must gate on the signal's own observable"
    assert "never a score to announce" in decisions, (
        "spec §3 bought this machinery to avoid the unsolicited 'correct!' turn"
    )


async def test_the_answer_key_reaches_the_client_only_after_the_attempt(
    db_session: AsyncSession,
) -> None:
    # The server grades (runs/commands.py) and records one attempt per block revision permanently, so
    # a payload the learner can read in devtools makes that record meaningless. The corrective
    # feedback the answered state owes them rides the interaction projection instead.
    user_id, study_id, quiz_id, _ = await seed_study(db_session)
    factory = session_factory(db_session)
    live_chat = LiveChatHub()

    before = await get_study_restore(
        session_factory=factory,
        live_chat=live_chat,
        user_id=user_id,
        study_id=study_id,
    )
    assert before.blocks[0].type == "quiz"
    assert "correct_answer" not in before.blocks[0].payload
    assert before.interactions == ()

    lifecycle = RunLifecycle(
        session_factory=factory,
        wake_channel=InMemoryStudyEventBus(),
        live_chat=live_chat,
    )
    submitted = await lifecycle.submit_interaction(
        user_id=user_id,
        study_id=study_id,
        command=QuizAnswerCommand(
            event_id=uuid4(),
            block_id=quiz_id,
            block_revision=1,
            kind="quiz_answer",
            payload=QuizAnswerPayload(answer="Semaphore"),
        ),
    )
    after = await get_study_restore(
        session_factory=factory,
        live_chat=live_chat,
        user_id=user_id,
        study_id=study_id,
    )

    assert "correct_answer" not in after.blocks[0].payload
    assert len(after.interactions) == 1
    assert after.interactions[0].state["correct"] is False
    assert after.interactions[0].state["answer"] == "Semaphore"
    assert after.interactions[0].state["correct_answer"] == "Mutex"
    assert submitted.receipt.state["correct_answer"] == "Mutex"


async def test_the_live_interaction_event_carries_the_answer_the_restore_would(
    db_session: AsyncSession,
) -> None:
    user_id, study_id, quiz_id, _ = await seed_study(db_session)
    factory = session_factory(db_session)
    lifecycle = RunLifecycle(
        session_factory=factory,
        wake_channel=InMemoryStudyEventBus(),
        live_chat=LiveChatHub(),
    )

    await lifecycle.submit_interaction(
        user_id=user_id,
        study_id=study_id,
        command=QuizAnswerCommand(
            event_id=uuid4(),
            block_id=quiz_id,
            block_revision=1,
            kind="quiz_answer",
            payload=QuizAnswerPayload(answer="Mutex"),
        ),
    )

    async with factory() as session:
        payload = await session.scalar(
            select(RunEvent.payload).where(
                RunEvent.study_id == study_id,
                RunEvent.kind == "interaction.recorded",
            )
        )
    assert payload is not None
    assert payload["state"]["correct_answer"] == "Mutex"


async def test_fill_blank_grading_is_case_and_whitespace_tolerant(
    db_session: AsyncSession,
) -> None:
    now = datetime.now(UTC)
    user = User()
    db_session.add(user)
    await db_session.flush()
    study = Study(
        user_id=user.id,
        title="Fill blank test",
        language="en",
        canvas_version=0,
        last_activity_at=now,
    )
    db_session.add(study)
    await db_session.flush()
    fill_blank_quiz = CanvasBlock(
        study_id=study.id,
        position=0,
        type="quiz",
        revision=1,
        status="active",
        semantic_label="Streaming quiz",
        payload={
            "question": "A canvas patch must be committed before it is ______.",
            "quiz_type": "fill_blank",
            "correct_answer": "streamed",
            "explanation": "Streaming is a persistence protocol.",
        },
    )
    db_session.add(fill_blank_quiz)
    await db_session.flush()
    user_id = user.id
    study_id = study.id
    quiz_id = fill_blank_quiz.id
    await db_session.commit()

    factory = session_factory(db_session)
    lifecycle = RunLifecycle(
        session_factory=factory,
        wake_channel=InMemoryStudyEventBus(),
        live_chat=LiveChatHub(),
    )

    capitalized = await lifecycle.submit_interaction(
        user_id=user_id,
        study_id=study_id,
        command=QuizAnswerCommand(
            event_id=uuid4(),
            block_id=quiz_id,
            block_revision=1,
            kind="quiz_answer",
            payload=QuizAnswerPayload(answer="Streamed"),
        ),
    )
    assert capitalized.receipt.state["correct"] is True, "Capitalized answer should be correct"

    async with factory() as session, session.begin():
        block = await session.get(CanvasBlock, quiz_id)
        assert block is not None
        block.revision = 2

    whitespace_padded = await lifecycle.submit_interaction(
        user_id=user_id,
        study_id=study_id,
        command=QuizAnswerCommand(
            event_id=uuid4(),
            block_id=quiz_id,
            block_revision=2,
            kind="quiz_answer",
            payload=QuizAnswerPayload(answer="  streamed  "),
        ),
    )
    assert whitespace_padded.receipt.state["correct"] is True, "Whitespace-padded answer should be correct"
