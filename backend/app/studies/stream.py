from __future__ import annotations

import asyncio
import json
import logging
import uuid
from collections.abc import AsyncGenerator
from datetime import UTC, datetime

import httpx
from pydantic import ValidationError
from starlette.requests import Request

from app.core.database import async_session
from app.core.events import StudyEventPublisher, study_event_bus
from app.core.exceptions import GenerationError
from app.core.supabase import upload_file
from app.generation.generator import (
    generate_study_content_stream,
    generate_study_content_stream_from_topic,
)
from app.generation.normalizer import (
    normalize_study_content,
    normalize_topic_source_markers,
)
from app.generation.parser import ParsedSlides, parse_pdf, parse_pptx
from app.generation.schemas import Block, StudyContent
from app.generation.section_renderer import (
    generate_preamble_blocks,
    generate_section_blocks,
    should_render_by_section,
)
from app.generation.validator import validate_study_content
from app.learn.schemas import StudyOutline
from app.studies.models import Study

logger = logging.getLogger(__name__)

# Strong references to background tasks so they aren't garbage-collected mid-run.
_background_tasks: set[asyncio.Task] = set()

_MIME_TO_EXT: dict[str, str] = {
    "image/png": "png",
    "image/jpeg": "jpg",
    "image/webp": "webp",
    "image/heic": "heic",
    "image/heif": "heif",
}

TopicTranscript = list[dict[str, str]]


async def _upload_study_images(
    parsed: ParsedSlides,
    study_id: uuid.UUID,
) -> dict[tuple[int, int], str]:
    """Upload all extracted images to Supabase in parallel.

    Returns a mapping of ``(slide_number, image_index)`` to public URL.
    """
    images = [img for slide in parsed.slides for img in slide.images]
    if not images:
        return {}

    async def _upload_one(img):
        ext = _MIME_TO_EXT.get(img.mime_type, "png")
        filename = f"images/slide{img.slide_number}_img{img.image_index}.{ext}"
        url = await upload_file(img.data, filename, study_id)
        return (img.slide_number, img.image_index), url

    results = await asyncio.gather(*[_upload_one(img) for img in images])
    return dict(results)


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


def _load_topic_transcript(source_text: str | None) -> TopicTranscript:
    if not source_text:
        raise GenerationError("Topic transcript is missing")

    try:
        raw = json.loads(source_text)
    except json.JSONDecodeError as e:
        raise GenerationError("Topic transcript is invalid JSON") from e

    if not isinstance(raw, list):
        raise GenerationError("Topic transcript must be a list")

    transcript: TopicTranscript = []
    for message in raw:
        if not isinstance(message, dict):
            raise GenerationError("Topic transcript messages must be objects")
        role = message.get("role")
        content = message.get("content")
        if role not in {"user", "assistant"} or not isinstance(content, str):
            raise GenerationError("Topic transcript messages are invalid")
        transcript.append({"role": role, "content": content})

    return transcript


def _parse_generated_content(full_message: str) -> StudyContent:
    try:
        return normalize_study_content(StudyContent.model_validate_json(full_message))
    except ValidationError as e:
        if any(error.get("type") == "json_invalid" for error in e.errors()):
            raise GenerationError(
                "Gemini returned incomplete JSON. The requested scope may be too "
                "large for one generation; try narrowing the study topic."
            ) from e
        raise


def _renumber_blocks(blocks: list[Block]) -> list[Block]:
    """Assign sequential ``id`` and ``order`` across a merged block list."""
    renumbered: list[Block] = []
    for index, block in enumerate(blocks, start=1):
        renumbered.append(
            block.model_copy(update={"id": f"blk_{index:02d}", "order": index})
        )
    return renumbered


async def _render_topic_by_sections(
    transcript: TopicTranscript,
    outline: StudyOutline,
    language: str,
    publisher: StudyEventPublisher,
) -> StudyContent:
    """Render an outline as preamble + N parallel section calls, merge in order."""
    section_count = len(outline.sections)
    total_calls = 1 + section_count  # preamble + sections

    await publisher.publish(
        _progress_event(
            "generating",
            45,
            f"Rendering {section_count} sections in parallel...",
        )
    )

    preamble_task = asyncio.create_task(
        generate_preamble_blocks(transcript, outline, language)
    )
    section_tasks: list[asyncio.Task[list[Block]]] = [
        asyncio.create_task(generate_section_blocks(transcript, outline, idx, language))
        for idx in range(section_count)
    ]
    all_tasks = [preamble_task, *section_tasks]

    completed = 0
    pending = set(all_tasks)
    try:
        while pending:
            done, pending = await asyncio.wait(
                pending, return_when=asyncio.FIRST_COMPLETED
            )
            for task in done:
                if task.exception() is not None:
                    # Cancel siblings; one failure aborts the whole study so the
                    # user retries from the (already-confirmed) outline.
                    for other in pending:
                        other.cancel()
                    raise task.exception()  # type: ignore[misc]
                completed += 1
                pct = 45 + int(45 * completed / total_calls)
                await publisher.publish(
                    _progress_event(
                        "generating",
                        pct,
                        f"Rendered {completed} of {total_calls} parts",
                    )
                )
    except BaseException:
        for task in all_tasks:
            if not task.done():
                task.cancel()
        raise

    preamble_blocks = preamble_task.result()
    section_blocks_lists = [task.result() for task in section_tasks]

    merged: list[Block] = list(preamble_blocks)
    for blocks in section_blocks_lists:
        merged.extend(blocks)
    merged = _renumber_blocks(merged)

    return StudyContent(
        title=outline.title,
        summary=outline.scope_summary,
        blocks=merged,
    )


async def _generation_pipeline(
    study_id: uuid.UUID,
    publisher: StudyEventPublisher,
) -> None:
    """
    Full generation pipeline that runs as a detached background task.

    Uses its own DB session so it keeps running if the SSE client disconnects.
    Publishes progress/complete/error events via ``publisher``; the SSE generator
    in ``study_stream`` subscribes to those events independently.

    To switch to Celery: extract this function into a @celery.task, replace
    ``publisher.publish`` with ``redis.publish``, and call it via ``.delay()``.
    """
    async with async_session() as session:
        try:
            study = await session.get(Study, study_id)
            if study is None:
                await publisher.publish(_error_event("Study not found"))
                return

            if study.source_type == "topic":
                await publisher.publish(
                    _progress_event("parsing", 10, "Reading topic transcript...")
                )
                transcript = _load_topic_transcript(study.source_text)
                study.total_slides = 1
                await session.commit()

                raw_outline = study.source_outline
                outline_model: StudyOutline | None = None
                use_section_pipeline = False
                if raw_outline is not None:
                    outline_model = StudyOutline.model_validate(raw_outline)
                    use_section_pipeline = should_render_by_section(outline_model)
                    plan_label = (
                        f"Loaded plan ({len(outline_model.sections)} sections)"
                        if use_section_pipeline
                        else "Loaded study plan"
                    )
                    await publisher.publish(
                        _progress_event("planning_loaded", 35, plan_label)
                    )

                if use_section_pipeline and outline_model is not None:
                    content = normalize_topic_source_markers(
                        await _render_topic_by_sections(
                            transcript,
                            outline_model,
                            study.language,
                            publisher,
                        )
                    )
                else:
                    await publisher.publish(
                        _progress_event("generating", 60, "Starting generation...")
                    )

                    message_chunks: list[str] = []
                    async for text in generate_study_content_stream_from_topic(
                        transcript,
                        study.language,
                        outline=raw_outline,
                    ):
                        message_chunks.append(text)

                    full_message = "".join(message_chunks)
                    if not full_message:
                        raise GenerationError("Empty response from Gemini")

                    content = normalize_topic_source_markers(
                        _parse_generated_content(full_message)
                    )

                await publisher.publish(
                    _progress_event("generating", 92, "Content generated")
                )

                await publisher.publish(
                    _progress_event("validating", 94, "Validating content...")
                )

                errors = validate_study_content(content, total_slides=1)
                if errors:
                    raise ValueError(f"Validation failed: {'; '.join(errors)}")

                await publisher.publish(
                    _progress_event("saving", 95, "Saving study...")
                )

                study.title = content.title
                study.summary = content.summary
                study.blocks = [
                    block.model_dump(by_alias=True) for block in content.blocks
                ]
                study.status = "ready"
                study.generated_at = datetime.now(UTC)
                await session.commit()

                await publisher.publish(_complete_event(str(study_id)))
                return

            # --- Step 1: Download file from storage ---
            await publisher.publish(
                _progress_event("parsing", 10, "Downloading file...")
            )

            if not study.source_file_url or not study.source_filename:
                raise GenerationError("Study source file is missing")

            async with httpx.AsyncClient() as http_client:
                resp = await http_client.get(study.source_file_url, timeout=60)
                resp.raise_for_status()
                file_content = resp.content

            ext = study.source_filename.rsplit(".", 1)[-1].lower()

            # --- Step 2: Parse ---
            await publisher.publish(
                _progress_event("parsing", 30, "Extracting slides...")
            )

            if ext == "pptx":
                parsed = await asyncio.to_thread(parse_pptx, file_content)
            elif ext == "pdf":
                parsed = await asyncio.to_thread(parse_pdf, file_content)
            else:
                raise ValueError(f"Unsupported file type: .{ext}")

            study.total_slides = parsed.total_slides
            await session.commit()

            n = parsed.total_slides
            await publisher.publish(
                _progress_event("parsing", 50, f"Extracted {n} slides")
            )

            # --- Step 2b: Upload extracted images ---
            image_url_map = await _upload_study_images(parsed, study_id)

            # --- Step 3: Generate ---
            await publisher.publish(
                _progress_event("generating", 60, "Starting generation...")
            )

            message_chunks: list[str] = []
            async for text in generate_study_content_stream(parsed, study.language):
                message_chunks.append(text)

            full_message = "".join(message_chunks)
            if not full_message:
                raise GenerationError("Empty response from Gemini")

            content = _parse_generated_content(full_message)

            await publisher.publish(
                _progress_event("generating", 85, "Content generated")
            )

            # --- Step 4: Validate ---
            await publisher.publish(
                _progress_event("validating", 90, "Validating content...")
            )

            errors = validate_study_content(content, parsed.total_slides)
            if errors:
                raise ValueError(f"Validation failed: {'; '.join(errors)}")

            # --- Step 5: Save ---
            await publisher.publish(_progress_event("saving", 95, "Saving study..."))

            study.title = content.title
            study.summary = content.summary
            blocks = [block.model_dump(by_alias=True) for block in content.blocks]
            for b in blocks:
                if b["type"] == "image_ref":
                    key = (b["slide_number"], b["image_index"])
                    b["image_url"] = image_url_map.get(key, "")
            study.blocks = blocks
            study.status = "ready"
            study.generated_at = datetime.now(UTC)
            await session.commit()

            await publisher.publish(_complete_event(str(study_id)))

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

            await publisher.publish(_error_event(error_msg))

        finally:
            publisher.close()


async def study_stream(
    study_id: uuid.UUID,
    request: Request,
) -> AsyncGenerator[dict, None]:
    """
    SSE generator that subscribes to generation events for ``study_id``.

    If generation is already running (e.g. client reconnected), subscribes to
    the existing pipeline without starting a new one. If not yet running, starts
    the pipeline as a background ``asyncio.Task`` so it survives client disconnects.
    """
    async with async_session() as session:
        study = await session.get(Study, study_id)
        if study is None:
            yield _error_event("Study not found")
            return

        if study.status == "ready":
            yield _complete_event(str(study_id))
            return

        if study.status == "failed" and not study_event_bus.is_generating(study_id):
            yield _error_event("Study generation failed")
            return

    # Subscribe first (registers queue), then create the task — this order
    # guarantees no events are missed in asyncio's single-threaded model.
    events = study_event_bus.subscribe(study_id)

    if not study_event_bus.is_generating(study_id):
        publisher = study_event_bus.start_generation(study_id)
        task = asyncio.create_task(_generation_pipeline(study_id, publisher))
        _background_tasks.add(task)
        task.add_done_callback(_background_tasks.discard)

    try:
        async for event in events:
            yield event
    except asyncio.CancelledError:
        # Client disconnected — pipeline keeps running in its background task.
        pass
