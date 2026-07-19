import asyncio
from typing import Literal

import filetype

from app.sources.parser.errors import ParseError
from app.sources.parser.formats import ParsedSlides, parse_pdf, parse_pptx

PPTX_MIME = "application/vnd.openxmlformats-officedocument.presentationml.presentation"
PDF_MIME = "application/pdf"

_Kind = Literal["pptx", "pdf"]
_PARSERS = {"pptx": parse_pptx, "pdf": parse_pdf}


def sniff_mime(content: bytes) -> tuple[_Kind, str]:
    """Identify a source by content, never by its client-supplied name (audit I15)."""
    guess = filetype.guess(content)
    mime = getattr(guess, "mime", None)
    if mime == PDF_MIME:
        return "pdf", PDF_MIME
    if mime == PPTX_MIME:
        return "pptx", PPTX_MIME
    raise ParseError("unsupported_mime", f"unsupported source type: {mime or 'unknown'}")


async def parse_source(
    content: bytes,
    *,
    max_bytes: int,
    max_pages: int,
    timeout_seconds: float,
) -> tuple[ParsedSlides, str]:
    """Sniff, cap, and parse a source off the event loop; returns the pages and sniffed mime."""
    if len(content) > max_bytes:
        raise ParseError("too_large", f"source exceeds the {max_bytes}-byte cap")
    kind, mime = sniff_mime(content)
    parser = _PARSERS[kind]
    try:
        parsed = await asyncio.wait_for(
            asyncio.to_thread(parser, content, max_pages),
            timeout=timeout_seconds,
        )
    except TimeoutError as exc:
        raise ParseError("parse_timeout", "parsing exceeded the time budget") from exc
    except ParseError:
        raise
    except Exception as exc:
        raise ParseError("parse_failed", "the source could not be parsed") from exc
    return parsed, mime
