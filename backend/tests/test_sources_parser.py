import asyncio

import pytest

from app.sources.parser import ParseError, parse_source
from app.sources.parser import ingest as ingest_module
from tests.fixtures.decks import synthetic_pdf, synthetic_pptx

CAPS = {"max_bytes": 50 * 1024 * 1024, "max_pages": 300, "timeout_seconds": 30.0}


async def test_parse_pptx_extracts_pages_notes_and_images() -> None:
    parsed, mime = await parse_source(synthetic_pptx(), **CAPS)

    assert mime == "application/vnd.openxmlformats-officedocument.presentationml.presentation"
    assert parsed.total_slides == 3
    first = parsed.slides[0]
    assert "Photosynthesis overview" in first.text
    assert "chemical energy" in first.text
    assert first.notes == "Open with the big picture."
    assert parsed.slides[1].notes is None
    images = parsed.slides[1].images
    assert len(images) == 1
    assert images[0].mime_type == "image/png"
    assert images[0].slide_number == 2
    assert images[0].data


async def test_parse_pdf_extracts_page_text() -> None:
    parsed, mime = await parse_source(synthetic_pdf(), **CAPS)

    assert mime == "application/pdf"
    assert parsed.total_slides == 2
    assert "Newton" in parsed.slides[0].text
    assert parsed.slides[0].notes is None


async def test_oversized_upload_is_a_typed_failure() -> None:
    with pytest.raises(ParseError) as excinfo:
        await parse_source(synthetic_pdf(), max_bytes=16, max_pages=300, timeout_seconds=30.0)
    assert excinfo.value.code == "too_large"


async def test_unsupported_content_is_a_typed_failure() -> None:
    with pytest.raises(ParseError) as excinfo:
        await parse_source(b"this is plainly not a deck", **CAPS)
    assert excinfo.value.code == "unsupported_mime"


async def test_too_many_pages_is_a_typed_failure() -> None:
    with pytest.raises(ParseError) as excinfo:
        await parse_source(synthetic_pptx(), max_bytes=CAPS["max_bytes"], max_pages=1, timeout_seconds=30.0)
    assert excinfo.value.code == "too_many_pages"


async def test_parse_timeout_is_a_typed_failure(monkeypatch: pytest.MonkeyPatch) -> None:
    def _slow(_content: bytes, _max_pages: int):
        import time

        time.sleep(1.0)
        raise AssertionError("the parser should have timed out")

    monkeypatch.setitem(ingest_module._PARSERS, "pdf", _slow)
    with pytest.raises(ParseError) as excinfo:
        await parse_source(synthetic_pdf(), max_bytes=CAPS["max_bytes"], max_pages=300, timeout_seconds=0.05)
    assert excinfo.value.code == "parse_timeout"


async def test_parse_failure_is_a_typed_failure(monkeypatch: pytest.MonkeyPatch) -> None:
    def _broken(_content: bytes, _max_pages: int):
        raise ValueError("corrupt")

    monkeypatch.setitem(ingest_module._PARSERS, "pdf", _broken)
    with pytest.raises(ParseError) as excinfo:
        await parse_source(synthetic_pdf(), **CAPS)
    assert excinfo.value.code == "parse_failed"


async def test_concurrent_parses_run_off_the_event_loop() -> None:
    results = await asyncio.gather(
        parse_source(synthetic_pptx(), **CAPS),
        parse_source(synthetic_pdf(), **CAPS),
    )
    assert results[0][0].total_slides == 3
    assert results[1][0].total_slides == 2
