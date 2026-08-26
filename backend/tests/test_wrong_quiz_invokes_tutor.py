"""
Regression test: wrong closed-quiz answer invokes the tutor and persists assistant message.

This test verifies that when a wrong answer is submitted via POST /studies/{id}/interactions
(kind=quiz_answer, correct=false), the system:
1. Creates a Run(trigger=interaction) with start_run_id set
2. Executes the run through the fake executor
3. Invokes the fake tutor model
4. Persists an assistant message in the database

This is a regression test ensuring the interaction -> run -> model -> message path works end-to-end.
"""

from datetime import UTC, datetime
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.canvas.models import CanvasBlock
from app.core.models import User
from app.core.wake_channel import InMemoryStudyEventBus
from app.runs.executor import FakeRunExecutor
from app.runs.lifecycle import RunLifecycle
from app.runs.live_chat import LiveChatHub
from app.runs.schemas import QuizAnswerCommand, QuizAnswerPayload
from app.runs.tasks import RunControl
from app.studies.models import Study, StudyMessage


def session_factory(db_session: AsyncSession) -> async_sessionmaker[AsyncSession]:
    bind = db_session.bind
    assert bind is not None
    return async_sessionmaker(bind, expire_on_commit=False)


async def seed_study_with_quiz(
    session: AsyncSession,
) -> tuple[UUID, UUID, UUID]:
    """Seed a study with a closed multiple-choice quiz."""
    now = datetime.now(UTC)
    user = User()
    session.add(user)
    await session.flush()
    study = Study(
        user_id=user.id,
        title="Wrong quiz regression",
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
    user_id = user.id
    study_id = study.id
    quiz_id = quiz.id
    await session.commit()
    return user_id, study_id, quiz_id


async def test_wrong_closed_quiz_answer_invokes_tutor_and_persists_message(
    db_session: AsyncSession,
) -> None:
    """
    Regression: wrong quiz answer via interactions endpoint invokes tutor and creates message.

    Verifies the full path:
    1. POST /studies/{id}/interactions with kind=quiz_answer, wrong answer
    2. Creates Run(trigger=interaction) with immediate start
    3. Executes through FakeRunExecutor
    4. Tutor model is invoked
    5. Assistant message persists to database
    """
    user_id, study_id, quiz_id = await seed_study_with_quiz(db_session)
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

    assert submitted.start_run_id is not None, "wrong answer starts immediate run"
    assert submitted.receipt.state["correct"] is False, "answer was graded as incorrect"

    await lifecycle.execute_run(submitted.start_run_id, RunControl(), FakeRunExecutor())

    async with factory() as session:
        messages = await session.scalars(
            select(StudyMessage)
            .where(StudyMessage.study_id == study_id)
            .order_by(StudyMessage.seq)
        )
        message_list = list(messages)

    assistant_messages = [m for m in message_list if m.role == "assistant"]
    assert len(assistant_messages) > 0, (
        "tutor must speak after wrong quiz answer: "
        "FakeRunExecutor should invoke fake tutor model and persist assistant message"
    )
    assert assistant_messages[0].run_id == submitted.start_run_id, (
        "assistant message should be from the interaction-triggered run"
    )
