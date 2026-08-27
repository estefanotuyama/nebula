import json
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


class StaleCanvasVersionError(ConflictError):
    code = "stale_canvas_version"

    def __init__(self, expected: int, actual: int) -> None:
        super().__init__(
            f"expected_canvas_version is stale. Retry the same patch; the canvas is now at version {actual}.",
            detail={"expected": expected, "actual": actual},
        )
        self.actual = actual


class InteractionAlreadyRecordedError(ConflictError):
    code = "interaction_already_recorded"


class QuickBlockLimitError(ConflictError):
    code = "quick_block_limit"


def rejected_items(exc: DomainError) -> str:
    """Render a rejection's structured detail as a clause a model can act on."""
    # PROMPTING.md §6 asks every rejection to name its offender. The HTTP handler below renders the
    # same field for a browser; this renders it for the model that has to fix the payload.
    return "" if exc.detail is None else f" Rejected: {json.dumps(exc.detail, default=str)}"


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
