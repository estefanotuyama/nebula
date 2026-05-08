from fastapi import Request
from fastapi.responses import JSONResponse


class NotFoundError(Exception):
    def __init__(self, entity: str = "Resource", id: str | None = None):
        self.entity = entity
        self.id = id
        self.message = f"{entity} not found" + (f": {id}" if id else "")


class BadRequestError(Exception):
    def __init__(self, message: str = "Bad request"):
        self.message = message


class ConflictError(Exception):
    """Raised when a request can't be applied to the resource's current state."""

    def __init__(self, message: str = "Conflict"):
        self.message = message


async def not_found_handler(request: Request, exc: NotFoundError) -> JSONResponse:
    return JSONResponse(status_code=404, content={"detail": exc.message})


async def bad_request_handler(request: Request, exc: BadRequestError) -> JSONResponse:
    return JSONResponse(status_code=400, content={"detail": exc.message})


async def conflict_handler(request: Request, exc: ConflictError) -> JSONResponse:
    return JSONResponse(status_code=409, content={"detail": exc.message})


class FileTooLargeError(Exception):
    def __init__(self, max_size_mb: int = 50):
        self.max_size_mb = max_size_mb
        self.message = f"File too large. Maximum size is {max_size_mb}MB"


class UnsupportedFileTypeError(Exception):
    def __init__(self):
        self.message = "Unsupported file type. Only .pptx and .pdf are allowed"


class GenerationError(Exception):
    def __init__(self, message: str = "Failed to generate study content"):
        self.message = message


async def generation_error_handler(request: Request, exc: GenerationError) -> JSONResponse:
    return JSONResponse(status_code=500, content={"detail": exc.message})


async def file_too_large_handler(request: Request, exc: FileTooLargeError) -> JSONResponse:
    return JSONResponse(status_code=413, content={"detail": exc.message})


async def unsupported_file_type_handler(request: Request, exc: UnsupportedFileTypeError) -> JSONResponse:
    return JSONResponse(status_code=422, content={"detail": exc.message})
