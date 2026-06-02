from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.chat.router import router as chat_router
from app.core.database import async_session
from app.core.exceptions import (
    BadRequestError,
    ConflictError,
    FileTooLargeError,
    GenerationError,
    NotFoundError,
    UnsupportedFileTypeError,
    bad_request_handler,
    conflict_handler,
    file_too_large_handler,
    generation_error_handler,
    not_found_handler,
    unsupported_file_type_handler,
)
from app.core.tracing import setup_logfire
from app.folders.router import router as folders_router
from app.generation.router import router as generation_router
from app.learn.router import router as learn_router
from app.studies.router import router as studies_router
from app.studies.service import fail_stale_processing_studies


@asynccontextmanager
async def lifespan(app: FastAPI):
    setup_logfire(app)
    # Reap studies orphaned in 'processing' by a previous crash/restart — the
    # generation event bus is in-memory, so no pipeline survives a restart.
    async with async_session() as session:
        await fail_stale_processing_studies(session)
        await session.commit()
    yield


app = FastAPI(title="Nebula API", version="0.1.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.add_exception_handler(NotFoundError, not_found_handler)
app.add_exception_handler(BadRequestError, bad_request_handler)
app.add_exception_handler(ConflictError, conflict_handler)
app.add_exception_handler(FileTooLargeError, file_too_large_handler)
app.add_exception_handler(UnsupportedFileTypeError, unsupported_file_type_handler)
app.add_exception_handler(GenerationError, generation_error_handler)

app.include_router(folders_router, prefix="/folders", tags=["folders"])
app.include_router(studies_router, prefix="/studies", tags=["studies"])
app.include_router(generation_router, prefix="/generation", tags=["generation"])
app.include_router(chat_router, prefix="/studies", tags=["chat"])
app.include_router(learn_router, prefix="/learn", tags=["learn"])


@app.get("/health")
async def health():
    return {"status": "ok"}
