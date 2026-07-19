from typing import ClassVar

from fastapi import Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse


class DomainError(Exception):
    status_code: ClassVar[int] = 400
    code: ClassVar[str] = "domain_error"

    def __init__(self, message: str, detail: object | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.detail = detail


class NotFoundError(DomainError):
    status_code = 404
    code = "not_found"

    def __init__(self, entity: str = "Resource", identifier: str | None = None) -> None:
        suffix = f": {identifier}" if identifier else ""
        super().__init__(f"{entity} not found{suffix}")


class BadRequestError(DomainError):
    status_code = 400
    code = "bad_request"


class ConflictError(DomainError):
    status_code = 409
    code = "conflict"


class CancellationRequestedError(ConflictError):
    code = "run_cancel_requested"


class StaleBlockRevisionError(ConflictError):
    code = "stale_block_revision"


class InteractionAlreadyRecordedError(ConflictError):
    code = "interaction_already_recorded"


async def domain_error_handler(_: Request, exc: Exception) -> JSONResponse:
    if not isinstance(exc, DomainError):
        raise exc

    content: dict[str, object] = {"code": exc.code, "message": exc.message}
    if exc.detail is not None:
        content["detail"] = exc.detail
    return JSONResponse(status_code=exc.status_code, content=content)


async def request_validation_error_handler(_: Request, exc: Exception) -> JSONResponse:
    if not isinstance(exc, RequestValidationError):
        raise exc
    detail = [
        {
            "location": list(error["loc"]),
            "message": error["msg"],
            "type": error["type"],
        }
        for error in exc.errors()
    ]
    return JSONResponse(
        status_code=422,
        content={"code": "validation_error", "message": "Invalid request", "detail": detail},
    )
