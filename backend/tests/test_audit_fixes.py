"""Unit tests locking the behavioral fixes from the LLM-backend audit.

Each test pins a specific finding so a regression fails fast at unit time.
"""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from app.chat.schemas import ChatRequest
from app.core.exceptions import GenerationError
from app.generation.normalizer import normalize_study_content
from app.generation.schemas import (
    DiagramBlock,
    HeadingBlock,
    StudyContent,
    TextBlock,
)
from app.learn.schemas import IntakeChatRequest
from app.studies.schemas import StudyUpdate


def _diagram(nodes, edges):
    return DiagramBlock(
        id="blk_01",
        order=1,
        diagram_type="flowchart",
        nodes=nodes,
        edges=edges,
    )


def test_diagram_edge_referencing_undefined_node_rejected():
    with pytest.raises(ValidationError, match="undefined node id"):
        _diagram(
            nodes=[{"id": "a", "label": "A"}],
            edges=[{"from": "a", "to": "ghost"}],
        )


def test_diagram_duplicate_node_ids_rejected():
    with pytest.raises(ValidationError, match="unique"):
        _diagram(
            nodes=[{"id": "a", "label": "A"}, {"id": "a", "label": "A2"}],
            edges=[],
        )


def test_diagram_valid_edges_accepted():
    block = _diagram(
        nodes=[{"id": "a", "label": "A"}, {"id": "b", "label": "B"}],
        edges=[{"from": "a", "to": "b"}],
    )
    assert len(block.edges) == 1


def test_normalizer_inserts_heading_when_heading_is_not_first():
    """A level-2 heading buried mid-document must NOT suppress the synthetic
    leading heading — the study has to open with its title."""
    content = StudyContent(
        title="Caching",
        summary="How caches work.",
        blocks=[
            TextBlock(id="blk_01", order=1, content="Intro text without a heading."),
            HeadingBlock(id="blk_02", order=2, level="2", text="Eviction"),
        ],
    )
    normalized = normalize_study_content(content)
    assert normalized.blocks[0].type == "heading"
    assert normalized.blocks[0].level == "1"


@pytest.mark.parametrize("blank", ["", "   ", "\n\t"])
def test_chat_request_rejects_blank_message(blank):
    with pytest.raises(ValidationError):
        ChatRequest(message=blank)


@pytest.mark.parametrize("blank", ["", "   "])
def test_intake_request_rejects_blank_message(blank):
    with pytest.raises(ValidationError):
        IntakeChatRequest(message=blank)


def test_study_update_rejects_blank_language():
    with pytest.raises(ValidationError):
        StudyUpdate(language="  ")


def test_load_topic_transcript_rejects_empty_list():
    from app.studies.stream import _load_topic_transcript

    with pytest.raises(GenerationError, match="empty"):
        _load_topic_transcript("[]")


@pytest.mark.asyncio
async def test_upload_study_images_skips_failed_uploads(monkeypatch):
    """One image failing must not abort the batch — it's dropped, not fatal."""
    import uuid

    from app.generation.parser import ImageRef, ParsedSlide, ParsedSlides
    from app.studies import stream as stream_mod

    parsed = ParsedSlides(
        slides=[
            ParsedSlide(
                number=1,
                text="t",
                notes=None,
                images=[
                    ImageRef(data=b"a", mime_type="image/png", slide_number=1, image_index=1),
                    ImageRef(data=b"b", mime_type="image/png", slide_number=1, image_index=2),
                ],
            )
        ],
        total_slides=1,
    )

    async def fake_upload(data, filename, study_id):
        if "img2" in filename:
            raise RuntimeError("supabase down")
        return f"https://x/{filename}"

    monkeypatch.setattr(stream_mod, "upload_file", fake_upload)
    result = await stream_mod._upload_study_images(parsed, uuid.uuid4())

    assert (1, 1) in result
    assert (1, 2) not in result


@pytest.mark.asyncio
async def test_supabase_send_with_retry_retries_5xx_then_succeeds(monkeypatch):
    """Transient 5xx is retried; a subsequent 200 is returned."""
    from unittest.mock import AsyncMock

    from app.core import supabase

    calls = {"n": 0}

    class _Resp:
        def __init__(self, code):
            self.status_code = code

    class _Client:
        async def request(self, method, url, **kwargs):
            calls["n"] += 1
            return _Resp(503 if calls["n"] == 1 else 200)

    monkeypatch.setattr(supabase.asyncio, "sleep", AsyncMock())
    resp = await supabase._send_with_retry(_Client(), "PUT", "http://x")

    assert resp.status_code == 200
    assert calls["n"] == 2
