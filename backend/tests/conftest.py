import os
import shutil
import tempfile
from collections.abc import AsyncIterator

if os.getenv("NEBULA_SMOKE_ARTIFACT"):
    _smoke_logfire_dir = tempfile.TemporaryDirectory(prefix="nebula-smoke-logfire-")
    os.environ["LOGFIRE_TOKEN"] = ""
    os.environ["LOGFIRE_CREDENTIALS_DIR"] = _smoke_logfire_dir.name
    for _endpoint in (
        "OTEL_EXPORTER_OTLP_ENDPOINT",
        "OTEL_EXPORTER_OTLP_TRACES_ENDPOINT",
        "OTEL_EXPORTER_OTLP_METRICS_ENDPOINT",
        "OTEL_EXPORTER_OTLP_LOGS_ENDPOINT",
    ):
        os.environ.pop(_endpoint, None)

import pydantic_ai.models
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.config import settings
from app.core.database import Base, get_db
from app.core.dependencies import current_user
from app.core.models import User
from app.main import app
from app.runs.executor import FakeRunExecutor
from app.runs.runtime import RunRuntime

pydantic_ai.models.ALLOW_MODEL_REQUESTS = False


@pytest_asyncio.fixture
async def db_session() -> AsyncIterator[AsyncSession]:
    engine = create_async_engine(settings.test_database_url, pool_pre_ping=True)
    session_factory = async_sessionmaker(engine, expire_on_commit=False)

    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)

    async with session_factory() as session:
        yield session

    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.drop_all)

    await engine.dispose()


@pytest_asyncio.fixture
async def client(db_session: AsyncSession) -> AsyncIterator[AsyncClient]:
    bind = db_session.bind
    assert bind is not None
    session_factory = async_sessionmaker(bind, expire_on_commit=False)
    user = User()
    db_session.add(user)
    await db_session.commit()

    async def override_get_db() -> AsyncIterator[AsyncSession]:
        try:
            yield db_session
            await db_session.commit()
        except Exception:
            await db_session.rollback()
            raise

    async def override_current_user() -> User:
        return user

    assets_dir = tempfile.mkdtemp(prefix="nebula-assets-")
    test_settings = settings.model_copy(
        update={
            "fake_model": True,
            "fake_model_delta_delay_seconds": 0.0,
            "stream_heartbeat_seconds": 0.05,
            "run_shutdown_grace_seconds": 0.05,
            "assets_dir": assets_dir,
        }
    )
    runtime = RunRuntime(
        session_factory=session_factory,
        settings=test_settings,
        executor=FakeRunExecutor(delay_seconds=0.0),
    )
    previous_runtime = app.state.runtime
    app.state.runtime = runtime
    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[current_user] = override_current_user
    transport = ASGITransport(app=app)
    try:
        async with AsyncClient(transport=transport, base_url="http://test") as test_client:
            yield test_client
    finally:
        await runtime.shutdown()
        app.state.runtime = previous_runtime
        app.dependency_overrides.clear()
        shutil.rmtree(assets_dir, ignore_errors=True)
