from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from app.core.config import settings
from app.core.database import async_session, engine
from app.core.dependencies import ensure_current_user
from app.core.exceptions import (
    DomainError,
    domain_error_handler,
    request_validation_error_handler,
)
from app.core.logfire import configure_logfire
from app.library.router import router as library_router
from app.memory.router import router as memory_router
from app.runs.router import router as runs_router
from app.runs.runtime import RunRuntime, assert_single_worker
from app.sources.router import router as sources_router
from app.studies.router import router as studies_router
from app.topics.router import router as topics_router


@asynccontextmanager
async def lifespan(application: FastAPI) -> AsyncIterator[None]:
    assert_single_worker(settings)
    configure_logfire(application, engine, settings)
    await ensure_current_user()
    runtime: RunRuntime = application.state.runtime
    await runtime.startup()
    try:
        yield
    finally:
        await runtime.shutdown()


app = FastAPI(title="Nebula API", version="2.0.0", lifespan=lifespan)
app.add_exception_handler(DomainError, domain_error_handler)
app.add_exception_handler(RequestValidationError, request_validation_error_handler)
app.state.runtime = RunRuntime(session_factory=async_session, settings=settings)
Path(settings.assets_dir).mkdir(parents=True, exist_ok=True)
app.mount("/assets", StaticFiles(directory=settings.assets_dir, check_dir=False), name="assets")
app.include_router(library_router)
app.include_router(memory_router)
app.include_router(studies_router)
app.include_router(topics_router)
app.include_router(sources_router)
app.include_router(runs_router)


class HealthResponse(BaseModel):
    status: str


@app.get("/health", response_model=HealthResponse)
async def health() -> HealthResponse:
    return HealthResponse(status="ok")
