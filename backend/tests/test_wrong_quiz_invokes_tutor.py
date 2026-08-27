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

import json
from datetime import UTC, datetime
from uuid import UUID, uuid4

from pydantic_ai.messages import (
    ModelMessage,
    ModelMessagesTypeAdapter,
    ModelRequest,
    ModelResponse,
    SystemPromptPart,
    TextPart,
    UserPromptPart,
)
from pydantic_ai.models.function import AgentInfo, FunctionModel, StreamFunctionDef
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.agents.models import AgentModelBindings, ModelBinding
from app.canvas.models import CanvasBlock
from app.core.models import User
from app.core.wake_channel import InMemoryStudyEventBus
from app.runs.executor import FakeRunExecutor, PydanticRunExecutor
from app.runs.lifecycle import RunLifecycle
from app.runs.live_chat import LiveChatHub
from app.runs.models import Run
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
            select(StudyMessage).where(StudyMessage.study_id == study_id).order_by(StudyMessage.seq)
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


async def test_empty_study_interaction_turn_still_calls_the_model(
    db_session: AsyncSession,
) -> None:
    user_id, study_id, quiz_id = await seed_study_with_quiz(db_session)
    factory = session_factory(db_session)
    lifecycle = _lifecycle(factory)
    run_id = await _submit_wrong_quiz(lifecycle, user_id=user_id, study_id=study_id, quiz_id=quiz_id)
    context = await lifecycle._execution_context(run_id)
    assert context is not None
    assert context.projection.user_prompt is None
    assert isinstance(context.projection.message_history[-1], ModelRequest)

    captured = await _execute_scripted_tutor(lifecycle, run_id)
    _assert_new_model_call_sees_the_miss(captured, prior_user_text=None)


async def test_interaction_turn_after_a_model_response_calls_the_model(
    db_session: AsyncSession,
) -> None:
    user_id, study_id, quiz_id = await seed_study_with_quiz(db_session)
    await seed_prior_completed_turn(db_session, study_id=study_id)
    factory = session_factory(db_session)
    lifecycle = _lifecycle(factory)
    run_id = await _submit_wrong_quiz(lifecycle, user_id=user_id, study_id=study_id, quiz_id=quiz_id)
    context = await lifecycle._execution_context(run_id)
    assert context is not None
    assert context.projection.user_prompt is None
    assert isinstance(context.projection.message_history[-1], ModelResponse)

    captured = await _execute_scripted_tutor(lifecycle, run_id)
    _assert_new_model_call_sees_the_miss(captured, prior_user_text="Teach me locks")


def _lifecycle(factory: async_sessionmaker[AsyncSession]) -> RunLifecycle:
    return RunLifecycle(
        session_factory=factory,
        wake_channel=InMemoryStudyEventBus(),
        live_chat=LiveChatHub(),
    )


async def _submit_wrong_quiz(
    lifecycle: RunLifecycle,
    *,
    user_id: UUID,
    study_id: UUID,
    quiz_id: UUID,
) -> UUID:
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
    return submitted.start_run_id


async def seed_prior_completed_turn(session: AsyncSession, *, study_id: UUID) -> None:
    now = datetime.now(UTC)
    run = Run(
        study_id=study_id,
        run_seq=1,
        trigger="message",
        status="completed",
        model_messages=_prior_turn_messages(),
        schema_version=1,
        started_at=now,
        completed_at=now,
    )
    session.add(run)
    await session.flush()
    session.add(StudyMessage(study_id=study_id, seq=1, run_id=run.id, role="user", content="Teach me locks"))
    session.add(
        StudyMessage(
            study_id=study_id,
            seq=2,
            run_id=run.id,
            role="assistant",
            content="A mutex has one owner.",
        )
    )
    await session.commit()


def _prior_turn_messages() -> list[dict[str, object]]:
    return json.loads(
        ModelMessagesTypeAdapter.dump_json(
            [
                ModelRequest(parts=[UserPromptPart(content="Teach me locks")]),
                ModelResponse(parts=[TextPart(content="A mutex has one owner.")]),
            ]
        ).decode()
    )


async def _execute_scripted_tutor(lifecycle: RunLifecycle, run_id: UUID) -> list[list[ModelMessage]]:
    captured: list[list[ModelMessage]] = []

    async def tutor_stream(messages: list[ModelMessage], _: AgentInfo):
        captured.append(list(messages))
        yield "Mutex is exclusive; a semaphore is a count."

    await lifecycle.execute_run(
        run_id,
        RunControl(),
        PydanticRunExecutor(bindings=_bindings(tutor_stream)),
    )
    return captured


def _assert_new_model_call_sees_the_miss(
    captured: list[list[ModelMessage]],
    *,
    prior_user_text: str | None,
) -> None:
    assert captured, "the repair turn must make a new model call"
    messages = captured[0]
    signals = _study_snapshot(messages)["interaction_signals"]
    assert isinstance(signals, list) and signals, "the attempt owner must reach the model"
    state = signals[0]["state"]
    assert isinstance(state, dict)
    assert state["correct"] is False
    # Decision 2 teaches the distinction the chosen answer missed; those fields are the card the
    # learner just saw. They live on the block, not on the attempt row, and the digest does not
    # carry them.
    assert state["question"] == "Which lock has one owner?"
    assert state["options"] == ["Mutex", "Semaphore"]
    assert state["correct_answer"] == "Mutex"
    assert state["explanation"] == "A mutex has one owner at a time."
    user_texts = _user_prompt_texts(messages)
    if prior_user_text is not None:
        assert prior_user_text in user_texts
        user_texts = [text for text in user_texts if text != prior_user_text]
    assert all(not text.strip() for text in user_texts), "do not fake a learner sentence"


def _study_snapshot(messages: list[ModelMessage]) -> dict[str, object]:
    marker = "<study_snapshot>"
    closer = "</study_snapshot>"
    for message in messages:
        if not isinstance(message, ModelRequest):
            continue
        for part in message.parts:
            if not isinstance(part, SystemPromptPart):
                continue
            start = part.content.find(marker)
            end = part.content.find(closer)
            if start == -1 or end == -1:
                continue
            payload = json.loads(part.content[start + len(marker) : end])
            assert isinstance(payload, dict)
            return payload
    raise AssertionError("the tutor request did not include a study snapshot")


def _user_prompt_texts(messages: list[ModelMessage]) -> list[str]:
    return [
        part.content
        for message in messages
        if isinstance(message, ModelRequest)
        for part in message.parts
        if isinstance(part, UserPromptPart) and isinstance(part.content, str)
    ]


def _bindings(tutor_stream: StreamFunctionDef) -> AgentModelBindings:
    return AgentModelBindings(
        tutor=ModelBinding(
            model=FunctionModel(stream_function=tutor_stream, model_name="scripted-tutor"),
            settings={"thinking": False},
        ),
        composer=ModelBinding(
            model=FunctionModel(_unused_nested, model_name="scripted-composer"),
            settings={"thinking": "low"},
        ),
        planner=ModelBinding(
            model=FunctionModel(_unused_nested, model_name="scripted-planner"),
            settings={"thinking": "xhigh"},
        ),
        illustrator=ModelBinding(
            model=FunctionModel(_unused_nested, model_name="scripted-illustrator"),
            settings={"thinking": "high"},
        ),
    )


def _unused_nested(_: list[ModelMessage], info: AgentInfo) -> ModelResponse:
    del info
    raise AssertionError("nested agents must not run on a text-only repair turn")
