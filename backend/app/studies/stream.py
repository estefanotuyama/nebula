from __future__ import annotations

import asyncio
import json
import logging
import uuid
from collections.abc import AsyncGenerator
from datetime import UTC, datetime

import httpx
from starlette.requests import Request

from app.core.database import async_session
from app.core.exceptions import GenerationError
from app.generation.generator import generate_study_content_stream
from app.generation.parser import parse_pdf, parse_pptx
from app.generation.schemas import StudyContent
from app.generation.validator import validate_study_content
from app.studies.models import Study

logger = logging.getLogger(__name__)


def _progress_event(step: str, progress: int, message: str) -> dict:
    return {
        "event": "progress",
        "data": json.dumps({"step": step, "progress": progress, "message": message}),
    }


def _complete_event(study_id: str) -> dict:
    return {
        "event": "complete",
        "data": json.dumps({"study_id": study_id}),
    }


def _error_event(message: str) -> dict:
    return {
        "event": "error",
        "data": json.dumps({"message": message}),
    }


def _thought_event(text: str) -> dict:
    return {
        "event": "thought",
        "data": json.dumps({"text": text}),
    }


async def study_stream(
    study_id: uuid.UUID,
    request: Request,
) -> AsyncGenerator[dict, None]:
    """SSE generator that runs the full generation pipeline.

    Steps: 1) Download file from storage, 2) Parse (PPTX/PDF), 3) Generate
    content via Gemini, 4) Validate, 5) Save to DB. Yields progress events.
    Raises GenerationError on failure.
    """
    async with async_session() as session:
        try:
            study = await session.get(Study, study_id)
            if study is None:
                yield _error_event("Study not found")
                return

            if study.status == "ready":
                yield _complete_event(str(study_id))
                return

            if study.status == "failed":
                yield _error_event("Study generation failed")
                return

            if study.status != "processing":
                yield _error_event(f"Unexpected study status: {study.status}")
                return

            # --- Step 1: Download file from storage ---
            yield _progress_event("parsing", 10, "Downloading file...")

            async with httpx.AsyncClient() as http_client:
                resp = await http_client.get(study.source_file_url, timeout=60)
                resp.raise_for_status()
                file_content = resp.content

            ext = study.source_filename.rsplit(".", 1)[-1].lower()

            # --- Step 2: Parse ---
            yield _progress_event("parsing", 30, "Extracting slides...")

            if ext == "pptx":
                parsed = await asyncio.to_thread(parse_pptx, file_content)
            elif ext == "pdf":
                parsed = await asyncio.to_thread(parse_pdf, file_content)
            else:
                raise ValueError(f"Unsupported file type: .{ext}")

            study.total_slides = parsed.total_slides
            await session.commit()

            yield _progress_event(
                "parsing", 50, f"Extracted {parsed.total_slides} slides"
            )

            if await request.is_disconnected():
                return

            # --- Step 3: Generate ---
            yield _progress_event("generating", 60, "Starting generation...")

            message_chunks: list[str] = []

            async for chunk_type, text in generate_study_content_stream(
                parsed, study.language
            ):
                if chunk_type == "thought":
                    yield _thought_event(text)
                else:
                    message_chunks.append(text)

                if await request.is_disconnected():
                    return

            full_message = "".join(message_chunks)
            if not full_message:
                raise GenerationError("Empty response from Gemini")

            content = StudyContent.model_validate_json(full_message)

            yield _progress_event("generating", 85, "Content generated")

            if await request.is_disconnected():
                return

            # --- Step 4: Validate ---
            yield _progress_event("validating", 90, "Validating content...")

            errors = validate_study_content(content, parsed.total_slides)
            if errors:
                raise ValueError(f"Validation failed: {'; '.join(errors)}")

            # --- Step 5: Save ---
            yield _progress_event("saving", 95, "Saving study...")

            study.title = content.title
            study.summary = content.summary
            study.blocks = [block.model_dump(by_alias=True) for block in content.blocks]
            study.status = "ready"
            study.generated_at = datetime.now(UTC)
            await session.commit()

            yield _complete_event(str(study_id))

        except asyncio.CancelledError:
            # Client disconnected — still finalize DB status if pipeline was running
            try:
                if study and study.status == "processing":
                    study.status = "failed"
                    await session.commit()
            except Exception:
                logger.exception("Failed to update status after cancellation")
            raise

        except Exception as e:
            error_msg = str(e) if not isinstance(e, GenerationError) else e.message
            logger.exception("Pipeline failed for study %s", study_id)

            try:
                await session.rollback()
                study = await session.get(Study, study_id)
                if study and study.status == "processing":
                    study.status = "failed"
                    await session.commit()
            except Exception:
                logger.exception("Failed to update status after error")

            yield _error_event(error_msg)
