"""Background work that settles after the Tutor spoke reaches the learner through the Tutor."""

from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.agents.deps import SettledWork
from app.canvas.models import CanvasBlock
from app.core.models import User
from app.core.wake_channel import InMemoryStudyEventBus
from app.illustration.executor import PydanticIllustrationExecutor
from app.illustration.service import IllustrationJobService
from app.runs.executor import FakeRunExecutor, RunExecutor, fake_model_bindings
from app.runs.lifecycle import RunLifecycle
from app.runs.live_chat import LiveChatHub
from app.runs.models import Run
from app.runs.schemas import SendMessageCommand
from app.runs.tasks import RunControl
from app.sources.ingestion import SourceIngestionService
from app.sources.storage import AssetStorage
from app.studies.models import StudyMessage
from app.studies.projection import build_study_projection
from app.studies.service import get_study_restore
from tests.fixtures.decks import synthetic_pptx


class _FailingExecutor(FakeRunExecutor):
    async def execute(self, *args, **kwargs):
        raise RuntimeError("provider unavailable")


class _Studio:
    """One learner's Study driven through the same services the runtime wires together."""

    def __init__(self, db_session: AsyncSession, tmp_path) -> None:
        assert db_session.bind is not None
        self.factory = async_sessionmaker(db_session.bind, expire_on_commit=False)
        self.bus = InMemoryStudyEventBus()
        self.storage = AssetStorage(str(tmp_path))
        self.live_chat = LiveChatHub()
        self.lifecycle = RunLifecycle(
            session_factory=self.factory,
            wake_channel=self.bus,
            live_chat=self.live_chat,
            storage=self.storage,
        )
        self.user_id: UUID
        self.study_id: UUID

    async def ask(self, message: str) -> tuple[UUID, ...]:
        async with self.factory() as session, session.begin():
            user = User()
            session.add(user)
            await session.flush()
            self.user_id = user.id
        created = await self.lifecycle.create_study(user_id=self.user_id, message=message)
        self.study_id = created.study_id
        return (await self.run(created.run_id)).job_ids

    async def run(self, run_id: UUID, executor: RunExecutor | None = None):
        return await self.lifecycle.execute_run(
            run_id, RunControl(), executor or FakeRunExecutor(delay_seconds=0)
        )

    async def say(self, content: str, *, source_ids: tuple[UUID, ...] = ()) -> UUID:
        turn = await self.lifecycle.send_message(
            user_id=self.user_id,
            study_id=self.study_id,
            command=SendMessageCommand(content=content, source_ids=source_ids, client_message_id=uuid4()),
        )
        return turn.receipt.run_id

    async def draw(self, job_id: UUID) -> UUID | None:
        service = IllustrationJobService(
            session_factory=self.factory,
            wake_channel=self.bus,
            executor=PydanticIllustrationExecutor(binding=fake_model_bindings(0.0).illustrator),
        )
        await service.run_job(job_id, RunControl())
        return await self.lifecycle.report_settled_job(job_id)

    async def news(self, run_id: UUID) -> tuple[SettledWork, ...]:
        async with self.factory() as session:
            projection = await build_study_projection(session, run_id=run_id, system_prompt="x")
        assert projection is not None
        return projection.snapshot.settled_work

    async def replies(self) -> list[str]:
        async with self.factory() as session:
            rows = await session.scalars(
                select(StudyMessage.content)
                .where(StudyMessage.study_id == self.study_id, StudyMessage.role == "assistant")
                .order_by(StudyMessage.seq)
            )
            return list(rows)


async def test_a_finished_drawing_gives_the_tutor_a_turn_that_knows_what_it_shows(
    db_session: AsyncSession, tmp_path
) -> None:
    studio = _Studio(db_session, tmp_path)
    (job_id,) = await studio.ask("Illustrate how gradient descent works")

    report = await studio.draw(job_id)

    assert report is not None
    (drawing,) = await studio.news(report)
    assert (drawing.kind, drawing.outcome) == ("drawing", "ready")
    assert drawing.shows and drawing.labels
    followups = await studio.run(report)
    assert (await studio.replies())[-1] == "The drawing is in place. Start at the ball and follow it down."
    assert followups.job_ids == () and followups.promoted_run_id is None


async def test_a_drawing_that_failed_is_reported_with_what_the_learner_sees_instead(
    db_session: AsyncSession, tmp_path
) -> None:
    studio = _Studio(db_session, tmp_path)
    (job_id,) = await studio.ask("Illustrate the broken gradient descent")

    report = await studio.draw(job_id)

    assert report is not None
    (drawing,) = await studio.news(report)
    assert (drawing.outcome, drawing.learner_sees, drawing.shows) == ("failed", "text_instead", None)


async def test_a_report_waits_for_the_turn_in_progress(db_session: AsyncSession, tmp_path) -> None:
    studio = _Studio(db_session, tmp_path)
    (job_id,) = await studio.ask("Illustrate how gradient descent works")
    question = await studio.say("What is a learning rate?")

    assert await studio.draw(job_id) is None

    followups = await studio.run(question)
    assert followups.promoted_run_id is not None
    async with studio.factory() as session:
        report = await session.get(Run, followups.promoted_run_id)
        assert report is not None and report.trigger == "work_settled"


async def test_a_message_sent_during_a_report_replaces_it_and_carries_the_news(
    db_session: AsyncSession, tmp_path
) -> None:
    studio = _Studio(db_session, tmp_path)
    (job_id,) = await studio.ask("Illustrate how gradient descent works")
    report = await studio.draw(job_id)
    assert report is not None

    question = await studio.say("What is a learning rate?")
    await studio.run(report)

    assert [work.outcome for work in await studio.news(question)] == ["ready"]
    followups = await studio.run(question)
    assert followups.promoted_run_id is None
    assert len(await studio.replies()) == 2


async def test_several_drawings_are_reported_once_when_the_last_settles(
    db_session: AsyncSession, tmp_path
) -> None:
    studio = _Studio(db_session, tmp_path)
    (first,) = await studio.ask("Illustrate how gradient descent works")
    (second,) = (await studio.run(await studio.say("Illustrate it again"))).job_ids

    assert await studio.draw(first) is None
    report = await studio.draw(second)

    assert report is not None
    async with studio.factory() as session:
        titles = await session.scalars(
            select(CanvasBlock.id).where(
                CanvasBlock.study_id == studio.study_id, CanvasBlock.type == "illustration"
            )
        )
        drawn = set(titles)
    # The first settled after the second question's turn had started, so neither has been heard yet.
    assert {work.block_id for work in await studio.news(report)} == drawn


async def test_a_failed_report_is_neither_retried_nor_shown_and_the_news_survives(
    db_session: AsyncSession, tmp_path
) -> None:
    studio = _Studio(db_session, tmp_path)
    (job_id,) = await studio.ask("Illustrate how gradient descent works")
    report = await studio.draw(job_id)
    assert report is not None

    followups = await studio.run(report, _FailingExecutor(delay_seconds=0))

    assert followups.run_ids == () and followups.promoted_run_id is None
    restored = await get_study_restore(
        session_factory=studio.factory,
        live_chat=studio.live_chat,
        user_id=studio.user_id,
        study_id=studio.study_id,
    )
    assert restored.run_error is None
    assert len(await studio.news(await studio.say("Go on"))) == 1


async def test_a_file_that_becomes_readable_after_its_message_was_answered_is_reported(
    db_session: AsyncSession, tmp_path
) -> None:
    studio = _Studio(db_session, tmp_path)
    await studio.ask("Teach me gradient descent")
    source = await studio.lifecycle.attach_source(
        user_id=studio.user_id, study_id=studio.study_id, filename="deck.pptx", content=synthetic_pptx()
    )
    await studio.run(await studio.say("Use my deck", source_ids=(source.id,)))
    ingestion = SourceIngestionService(
        session_factory=studio.factory,
        storage=studio.storage,
        wake_channel=studio.bus,
        max_bytes=10_000_000,
        max_pages=50,
        timeout_seconds=30.0,
    )
    await ingestion.run_ingestion(source.id, RunControl())

    (report,) = await studio.lifecycle.report_settled_source(source.id)

    assert [(work.kind, work.outcome, work.title) for work in await studio.news(report)] == [
        ("source", "ready", "deck.pptx")
    ]
