from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from pydantic import BaseModel

from app.core.config import settings
from app.core.database import engine
from app.core.dependencies import ensure_current_user
from app.core.exceptions import DomainError, domain_error_handler
from app.core.logfire import configure_logfire


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    configure_logfire(app, engine, settings)
    await ensure_current_user()
    yield


app = FastAPI(title="Nebula API", version="2.0.0", lifespan=lifespan)
app.add_exception_handler(DomainError, domain_error_handler)


class HealthResponse(BaseModel):
    status: str


@app.get("/health", response_model=HealthResponse)
async def health() -> HealthResponse:
    return HealthResponse(status="ok")
