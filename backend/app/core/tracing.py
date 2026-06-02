"""Pydantic Logfire setup.

Single entry point called from ``main.py`` lifespan. Instruments FastAPI,
httpx, asyncpg, and Pydantic AI. Without ``LOGFIRE_TOKEN`` set, Logfire is
a no-op (`send_to_logfire="if-token-present"`), so local dev without a
token still runs cleanly — no traces, no errors.

Auth: set ``LOGFIRE_TOKEN`` (write token from the Logfire project) in
``.env`` or the process env. Cloud and self-host both work via the same
token mechanism.
"""

from __future__ import annotations

import logging

import logfire
from fastapi import FastAPI

logger = logging.getLogger(__name__)


def setup_logfire(app: FastAPI) -> None:
    logfire.configure(
        service_name="nebula-backend",
        send_to_logfire="if-token-present",
        # Per-SQL/HTTP spans are valuable in the Logfire UI but spam the local
        # dev console (every BEGIN/COMMIT/ROLLBACK + pool pre-ping). Keep them
        # off stdout; they still flow to the cloud when LOGFIRE_TOKEN is set.
        console=False,
    )
    logfire.instrument_pydantic_ai()
    logfire.instrument_fastapi(app)
    logfire.instrument_httpx(capture_all=True)
    logfire.instrument_asyncpg()
    logger.info("Logfire instrumentation enabled")
