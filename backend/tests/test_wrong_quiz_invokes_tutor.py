import json
from datetime import UTC, datetime
from uuid import UUID, uuid4

from pydantic_ai.messages import (
    ModelMessage,
    ModelMessagesTypeAdapter,
    ModelRequest,
    ModelResponse,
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
from app.runs.schemas import QuizAnswerCommand, QuizAnswerPayload, SendMessageCommand
from app.runs.tasks import RunControl
from app.studies.models import Study, StudyMessage


def session_factory(db_session: AsyncSession) -> async_sessionmaker[AsyncSession]:
    bind = db_session.bind
    assert bind is not None
    return async_sessionmaker(bind, expire_on_commit=False)


async def seed_study_with_quiz(
    session: AsyncSession,
) -> tuple[UUID, UUID, UUID]:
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


async def test_wrong_closed_quiz_does_not_append_until_the_learner_asks(
    db_session: AsyncSession,
) -> None:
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

    assert submitted.start_run_id is None, "a miss must not start a compose pass of its own"
    assert submitted.receipt.state["correct"] is False

    async with factory() as session:
        messages = list(await session.scalars(select(StudyMessage).where(StudyMessage.study_id == study_id)))
        types = list(
            await session.scalars(
                select(CanvasBlock.type)
                .where(CanvasBlock.study_id == study_id)
                .order_by(CanvasBlock.position)
            )
        )
    assert messages == []
    assert types == ["quiz"]

    turn = await lifecycle.send_message(
        user_id=user_id,
        study_id=study_id,
        command=SendMessageCommand(content="Why was that wrong?", client_message_id=uuid4()),
    )
    await lifecycle.execute_run(turn.receipt.run_id, RunControl(), FakeRunExecutor())

    async with factory() as session:
        assistant_messages = list(
            await session.scalars(
                select(StudyMessage).where(
                    StudyMessage.study_id == study_id,
                    StudyMessage.role == "assistant",
                )
            )
        )
        types = list(
            await session.scalars(
                select(CanvasBlock.type)
                .where(CanvasBlock.study_id == study_id)
                .order_by(CanvasBlock.position)
            )
        )
    assert assistant_messages, "the tutor may still respond once the learner asks"
    assert assistant_messages[0].run_id == turn.receipt.run_id
    assert types[0] == "quiz"
    assert "heading" in types


async def test_empty_study_next_turn_still_calls_the_model_with_the_miss(
    db_session: AsyncSession,
) -> None:
    user_id, study_id, quiz_id = await seed_study_with_quiz(db_session)
    factory = session_factory(db_session)
    lifecycle = _lifecycle(factory)
    run_id = await _ask_after_wrong_quiz(lifecycle, user_id=user_id, study_id=study_id, quiz_id=quiz_id)
    context = await lifecycle._execution_context(run_id)
    assert context is not None
    assert context.projection.user_prompt == "Why was that wrong?"

    captured = await _execute_scripted_tutor(lifecycle, run_id)
    _assert_new_model_call_sees_the_miss(captured, expected_user_texts=("Why was that wrong?",))


async def test_next_turn_after_a_model_response_calls_the_model_with_the_miss(
    db_session: AsyncSession,
) -> None:
    user_id, study_id, quiz_id = await seed_study_with_quiz(db_session)
    await seed_prior_completed_turn(db_session, study_id=study_id)
    factory = session_factory(db_session)
    lifecycle = _lifecycle(factory)
    run_id = await _ask_after_wrong_quiz(lifecycle, user_id=user_id, study_id=study_id, quiz_id=quiz_id)
    context = await lifecycle._execution_context(run_id)
    assert context is not None
    assert context.projection.user_prompt == "Why was that wrong?"

    captured = await _execute_scripted_tutor(lifecycle, run_id)
    _assert_new_model_call_sees_the_miss(
        captured,
        expected_user_texts=("Teach me locks", "Why was that wrong?"),
    )


def _lifecycle(factory: async_sessionmaker[AsyncSession]) -> RunLifecycle:
    return RunLifecycle(
        session_factory=factory,
        wake_channel=InMemoryStudyEventBus(),
        live_chat=LiveChatHub(),
    )


async def _ask_after_wrong_quiz(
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
    assert submitted.start_run_id is None, "a miss must not start a compose pass of its own"
    turn = await lifecycle.send_message(
        user_id=user_id,
        study_id=study_id,
        command=SendMessageCommand(content="Why was that wrong?", client_message_id=uuid4()),
    )
    return turn.receipt.run_id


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
    expected_user_texts: tuple[str, ...],
) -> None:
    assert captured, "the follow-up turn must make a new model call"
    messages = captured[0]
    signals = _study_snapshot(messages)["interaction_signals"]
    assert isinstance(signals, list) and signals, "the attempt owner must reach the model"
    state = signals[0]["state"]
    assert isinstance(state, dict)
    assert state["correct"] is False
    # The interaction decision teaches the distinction the chosen answer missed. Those fields are
    # the card the learner just saw; they live on the block, not on the attempt row or digest.
    assert state["question"] == "Which lock has one owner?"
    assert state["options"] == ["Mutex", "Semaphore"]
    assert state["correct_answer"] == "Mutex"
    assert state["explanation"] == "A mutex has one owner at a time."
    user_texts = _user_prompt_texts(messages)
    for expected in expected_user_texts:
        assert expected in user_texts
    leftover = [
        text
        for text in user_texts
        if text not in expected_user_texts and not text.startswith("<study_context>")
    ]
    assert all(not text.strip() for text in leftover), "do not fake a learner sentence"


def _study_snapshot(messages: list[ModelMessage]) -> dict[str, object]:
    marker = "<study_snapshot>"
    closer = "</study_snapshot>"
    for message in messages:
        if not isinstance(message, ModelRequest):
            continue
        for part in message.parts:
            if (
                not isinstance(part, UserPromptPart)
                or not isinstance(part.content, str)
                or not part.content.startswith("<study_context>")
            ):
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
