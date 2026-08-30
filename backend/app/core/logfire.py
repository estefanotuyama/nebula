import logfire
from fastapi import FastAPI
from sqlalchemy.ext.asyncio import AsyncEngine
from starlette.requests import Request
from starlette.websockets import WebSocket

from app.core.config import Settings


def drop_fastapi_request_attributes(
    _request: Request | WebSocket,
    _attributes: dict[str, object],
) -> None:
    return None


def configure_logfire(app: FastAPI, engine: AsyncEngine, settings: Settings) -> None:
    logfire.configure(
        token=settings.logfire_token or None,
        environment=settings.logfire_environment,
        send_to_logfire="if-token-present",
        service_name="nebula-api",
        distributed_tracing=False,
    )
    logfire.instrument_fastapi(
        app,
        capture_headers=False,
        request_attributes_mapper=drop_fastapi_request_attributes,
        record_send_receive=False,
        extra_spans=False,
    )
    logfire.instrument_httpx(
        capture_all=False,
        capture_headers=False,
        capture_request_body=False,
        capture_response_body=False,
    )
    logfire.instrument_pydantic_ai(
        include_content=False,
        include_binary_content=False,
        include_model_request_parameters=False,
        version=5,
    )
    if settings.logfire_token:
        logfire.instrument_sqlalchemy(engine=engine)
