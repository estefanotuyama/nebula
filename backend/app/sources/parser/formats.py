from collections.abc import Iterator
from dataclasses import dataclass
from io import BytesIO

import fitz
from pptx import Presentation
from pptx.presentation import Presentation as PptxPresentation

from app.sources.parser.errors import ParseError


@dataclass
class ImageRef:
    data: bytes
    mime_type: str
    slide_number: int
    image_index: int


@dataclass
class ParsedSlide:
    number: int
    text: str
    notes: str | None
    images: list[ImageRef]


@dataclass
class ParsedSlides:
    slides: list[ParsedSlide]
    total_slides: int


_EXT_TO_MIME: dict[str, str] = {
    "png": "image/png",
    "jpeg": "image/jpeg",
    "jpg": "image/jpeg",
    "webp": "image/webp",
    "heic": "image/heic",
    "heif": "image/heif",
}


def _ext_to_mime(ext: str) -> str | None:
    return _EXT_TO_MIME.get(ext.lower())


def _extract_text_from_presentation(prs: PptxPresentation) -> list[str]:
    texts = []
    for slide in prs.slides:
        slide_text = []
        for shape in slide.shapes:
            text_frame = getattr(shape, "text_frame", None)
            if text_frame:
                for paragraph in text_frame.paragraphs:
                    text = paragraph.text.strip()
                    if text:
                        slide_text.append(text)
        texts.append("\n".join(slide_text))
    return texts


def _extract_images_from_presentation(
    prs: PptxPresentation,
) -> Iterator[tuple[int, int, str, bytes]]:
    """Yields (slide_number, image_index, mime_type, image_data)."""
    for slide_idx, slide in enumerate(prs.slides, start=1):
        image_idx = 0
        for shape in slide.shapes:
            image = getattr(shape, "image", None)
            if image:
                image_idx += 1
                yield (slide_idx, image_idx, image.content_type, image.blob)


def _extract_speaker_notes(prs: PptxPresentation) -> list[str | None]:
    notes = []
    for slide in prs.slides:
        if slide.has_notes_slide and slide.notes_slide.notes_text_frame:
            text = slide.notes_slide.notes_text_frame.text.strip()
            notes.append(text if text else None)
        else:
            notes.append(None)
    return notes


def parse_pptx(file_content: bytes, max_pages: int) -> ParsedSlides:
    """Extract text, speaker notes, and images from a PPTX file."""
    prs = Presentation(BytesIO(file_content))

    if len(prs.slides) > max_pages:
        raise ParseError("too_many_pages", f"deck exceeds the {max_pages}-page cap")

    texts = _extract_text_from_presentation(prs)
    notes_list = _extract_speaker_notes(prs)

    image_map: dict[int, list[ImageRef]] = {}
    for slide_num, img_idx, mime, data in _extract_images_from_presentation(prs):
        if slide_num not in image_map:
            image_map[slide_num] = []
        image_map[slide_num].append(
            ImageRef(
                data=data,
                mime_type=mime,
                slide_number=slide_num,
                image_index=img_idx,
            )
        )

    slides = []
    for idx, (text, notes) in enumerate(zip(texts, notes_list, strict=True), start=1):
        slides.append(
            ParsedSlide(
                number=idx,
                text=text,
                notes=notes,
                images=image_map.get(idx, []),
            )
        )

    return ParsedSlides(slides=slides, total_slides=len(slides))


def parse_pdf(file_content: bytes, max_pages: int) -> ParsedSlides:
    """Extract text and images from a PDF file."""
    doc = fitz.open(stream=file_content, filetype="pdf")

    if doc.page_count > max_pages:
        raise ParseError("too_many_pages", f"document exceeds the {max_pages}-page cap")

    slides = []
    for page_num, page in enumerate(doc.pages(), start=1):
        text = page.get_text().strip()

        images = []
        img_list = page.get_images()
        for img_idx, img in enumerate(img_list, start=1):
            xref = img[0]
            base_image = doc.extract_image(xref)
            mime_type = _ext_to_mime(base_image["ext"])
            if mime_type is None:
                continue
            images.append(
                ImageRef(
                    data=base_image["image"],
                    mime_type=mime_type,
                    slide_number=page_num,
                    image_index=img_idx,
                )
            )

        slides.append(
            ParsedSlide(
                number=page_num,
                text=text,
                notes=None,
                images=images,
            )
        )

    return ParsedSlides(slides=slides, total_slides=len(slides))
