import logfire
from fastapi import FastAPI
from sqlalchemy.ext.asyncio import AsyncEngine

from app.core.config import Settings


def configure_logfire(app: FastAPI, engine: AsyncEngine, settings: Settings) -> None:
    if not settings.logfire_token:
        return

    logfire.configure(token=settings.logfire_token, environment=settings.logfire_environment)
    logfire.instrument_fastapi(app)
    logfire.instrument_sqlalchemy(engine=engine)
    logfire.instrument_httpx()
    logfire.instrument_pydantic_ai()
