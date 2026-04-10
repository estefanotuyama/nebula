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


async def not_found_handler(request: Request, exc: NotFoundError) -> JSONResponse:
    return JSONResponse(status_code=404, content={"detail": exc.message})


async def bad_request_handler(request: Request, exc: BadRequestError) -> JSONResponse:
    return JSONResponse(status_code=400, content={"detail": exc.message})
