import asyncio
from functools import partial

import pytest
from alembic.config import Config
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from alembic import command

ASYNC_TEST_URL = "postgresql+asyncpg://postgres:postgres@localhost:5432/nebula_test"
SYNC_TEST_URL = "postgresql+psycopg://postgres:postgres@localhost:5432/nebula_test"


@pytest.fixture(scope="module")
def alembic_cfg() -> Config:
    cfg = Config("alembic.ini")
    cfg.set_main_option("sqlalchemy.url", SYNC_TEST_URL)
    return cfg


async def _run_in_thread(fn, *args):
    loop = asyncio.get_event_loop()
    return await loop.run_in_executor(None, partial(fn, *args))


async def test_migrations_create_tables(alembic_cfg: Config):
    await _run_in_thread(command.upgrade, alembic_cfg, "head")

    engine = create_async_engine(ASYNC_TEST_URL)
    async with engine.begin() as conn:
        result = await conn.execute(
            text(
                "SELECT table_name FROM information_schema.tables "
                "WHERE table_schema = 'public' "
                "AND table_name IN ('folders', 'studies') "
                "ORDER BY table_name"
            )
        )
        tables = [row[0] for row in result.fetchall()]
    await engine.dispose()

    assert "folders" in tables
    assert "studies" in tables

    await _run_in_thread(command.downgrade, alembic_cfg, "base")
