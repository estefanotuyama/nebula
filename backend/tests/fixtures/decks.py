"""Synthetic source decks, authored programmatically (§4.8). No real course material lives in the repo."""

from io import BytesIO

import fitz
from PIL import Image
from pptx import Presentation
from pptx.util import Inches

PPTX_SLIDES = (
    ("Photosynthesis overview", "Plants convert light into chemical energy.", "Open with the big picture."),
    ("The light reactions", "Chlorophyll absorbs photons in the thylakoid membrane.", None),
    ("The Calvin cycle", "Carbon fixation builds sugar from carbon dioxide.", "Mention the fixing enzyme."),
)
PDF_PAGES = (
    "Newton's first law: an object stays at rest unless acted on by a force.",
    "Newton's second law: force equals mass times acceleration.",
)
IMAGE_SLIDE_INDEX = 1


def _png_bytes() -> bytes:
    buffer = BytesIO()
    Image.new("RGB", (4, 4), (12, 34, 56)).save(buffer, format="PNG")
    return buffer.getvalue()


def synthetic_pptx() -> bytes:
    presentation = Presentation()
    blank = presentation.slide_layouts[6]
    png = _png_bytes()
    for index, (title, body, notes) in enumerate(PPTX_SLIDES):
        slide = presentation.slides.add_slide(blank)
        box = slide.shapes.add_textbox(Inches(1), Inches(1), Inches(6), Inches(3))
        frame = box.text_frame
        frame.text = title
        frame.add_paragraph().text = body
        if index == IMAGE_SLIDE_INDEX:
            slide.shapes.add_picture(BytesIO(png), Inches(1), Inches(4))
        notes_frame = slide.notes_slide.notes_text_frame
        if notes is not None and notes_frame is not None:
            notes_frame.text = notes
    buffer = BytesIO()
    presentation.save(buffer)
    return buffer.getvalue()


def synthetic_pdf() -> bytes:
    document = fitz.open()
    for text in PDF_PAGES:
        page = document.new_page()
        page.insert_text((72, 72), text)
    data = document.tobytes()
    document.close()
    return data
