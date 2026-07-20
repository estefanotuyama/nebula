import logfire
from fastapi import FastAPI
from sqlalchemy.ext.asyncio import AsyncEngine

from app.core.config import Settings


def configure_logfire(app: FastAPI, engine: AsyncEngine, settings: Settings) -> None:
    # 'if-token-present' keeps the console exporter working with no token, so spans and
    # logfire.error(..., _exc_info=...) tracebacks reach the terminal in local dev; spans
    # only ship to Logfire once a token is set.
    logfire.configure(
        token=settings.logfire_token or None,
        environment=settings.logfire_environment,
        send_to_logfire="if-token-present",
        service_name="nebula-api",
    )
    logfire.instrument_fastapi(app)
    logfire.instrument_httpx()
    logfire.instrument_pydantic_ai()
    if settings.logfire_token:
        # Per-query spans are a firehose in the terminal; keep them for the Logfire backend only.
        logfire.instrument_sqlalchemy(engine=engine)
