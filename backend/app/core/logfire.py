import logfire
from fastapi import FastAPI
from sqlalchemy.ext.asyncio import AsyncEngine
from starlette.requests import Request
from starlette.websockets import WebSocket
from typing_extensions import TypedDict

from app.core.config import Settings

_ERROR_FRAME_LIMIT = 8


class SafeExceptionAttributes(TypedDict):
    error_type: str
    error_frames: tuple[str, ...]


def safe_exception_attributes(exc: BaseException) -> SafeExceptionAttributes:
    frames: list[str] = []
    traceback = exc.__traceback__
    while traceback is not None:
        module = traceback.tb_frame.f_globals.get("__name__", "<unknown>")
        function = traceback.tb_frame.f_code.co_name
        frames.append(f"{module}:{function}:{traceback.tb_lineno}")
        traceback = traceback.tb_next

    return {
        "error_type": type(exc).__name__,
        "error_frames": tuple(frames[-_ERROR_FRAME_LIMIT:]),
    }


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
        console=logfire.ConsoleOptions(min_log_level="warning"),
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
        include_content=settings.logfire_pydantic_ai_include_content,
        include_binary_content=False,
        include_model_request_parameters=False,
        version=5,
    )
    if settings.logfire_sqlalchemy_enabled:
        logfire.instrument_sqlalchemy(engine=engine)
