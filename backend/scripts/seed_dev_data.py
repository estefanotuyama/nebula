"""Seed one Topic + one Study + a synthetic sample-deck Source into the dev database (§4.8 M5).

The deck is the synthetic fixture from tests/fixtures/decks.py — no real course material lives in the
repo. Run against a migrated dev database (make backend-migrate); pair with make reset-db for a clean
slate. Ingestion runs inline so the Source lands 'ready' with parsed pages, ready to study in fake
model mode.

Usage: uv run python scripts/seed_dev_data.py
"""

import asyncio
import sys
from datetime import UTC, datetime

from app.core.config import settings
from app.core.database import async_session, engine
from app.core.dependencies import get_or_create_current_user
from app.core.wake_channel import InMemoryStudyEventBus
from app.runs.tasks import RunControl
from app.sources.ingestion import SourceIngestionService
from app.sources.service import prepare_source
from app.sources.storage import AssetStorage
from app.studies.models import Study
from app.topics.models import Topic
from tests.fixtures.decks import synthetic_pptx

TOPIC_NAME = "Photosynthesis"
TOPIC_GOAL = "Understand how plants convert light into chemical energy."
STUDY_TITLE = "Photosynthesis — first lesson"
DECK_FILENAME = "photosynthesis.pptx"


async def _seed() -> tuple[str, str]:
    storage = AssetStorage(settings.assets_dir)
    now = datetime.now(UTC)
    async with async_session() as session, session.begin():
        user = await get_or_create_current_user(session)
        topic = Topic(user_id=user.id, name=TOPIC_NAME, goal=TOPIC_GOAL)
        session.add(topic)
        await session.flush()
        study = Study(
            user_id=user.id,
            topic_id=topic.id,
            title=STUDY_TITLE,
            language="en",
            canvas_version=0,
            last_activity_at=now,
        )
        session.add(study)
        await session.flush()
        source = prepare_source(
            storage,
            user_id=user.id,
            study_id=study.id,
            filename=DECK_FILENAME,
            content=synthetic_pptx(),
            max_bytes=settings.source_max_bytes,
        )
        session.add(source)
        await session.flush()
        topic_id = topic.id
        study_id = study.id
        source_id = source.id

    ingestion = SourceIngestionService(
        session_factory=async_session,
        storage=storage,
        wake_channel=InMemoryStudyEventBus(),
        max_bytes=settings.source_max_bytes,
        max_pages=settings.source_max_pages,
        timeout_seconds=settings.source_parse_timeout_seconds,
    )
    await ingestion.run_ingestion(source_id, RunControl())
    return f"/topics/{topic_id}", f"/studies/{study_id}"


async def _main() -> None:
    try:
        topic_path, study_path = await _seed()
    finally:
        await engine.dispose()
    sys.stdout.write(f"Seeded topic {topic_path} and study {study_path} with a synthetic deck.\n")


def main() -> None:
    asyncio.run(_main())


if __name__ == "__main__":
    main()
