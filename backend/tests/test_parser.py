from pathlib import Path

from app.generation.parser import ParsedSlides, parse_pdf, parse_pptx

FIXTURES_DIR = Path(__file__).parent / "fixtures"


def test_parse_pptx_text():
    content = (FIXTURES_DIR / "test.pptx").read_bytes()

    result = parse_pptx(content)

    assert isinstance(result, ParsedSlides)
    assert result.total_slides == 3
    assert len(result.slides) == 3

    assert "Test Presentation" in result.slides[0].text
    assert "Main Points" in result.slides[1].text
    assert "Conclusion" in result.slides[2].text


def test_parse_pptx_notes():
    content = (FIXTURES_DIR / "test.pptx").read_bytes()

    result = parse_pptx(content)

    assert (
        result.slides[0].notes
        == "Welcome to the test presentation. This is the first slide."
    )
    assert result.slides[1].notes is None
    assert result.slides[2].notes is None


def test_parse_pptx_images():
    content = (FIXTURES_DIR / "test.pptx").read_bytes()

    result = parse_pptx(content)

    for slide in result.slides:
        assert slide.images == []


def test_parse_pdf_text():
    content = (FIXTURES_DIR / "test.pdf").read_bytes()

    result = parse_pdf(content)

    assert isinstance(result, ParsedSlides)
    assert result.total_slides == 2
    assert len(result.slides) == 2

    assert "Test PDF Document" in result.slides[0].text
    assert "This is the first page" in result.slides[0].text
    assert "Page Two" in result.slides[1].text
    assert "second page" in result.slides[1].text


def test_parse_pdf_images():
    content = (FIXTURES_DIR / "test.pdf").read_bytes()

    result = parse_pdf(content)

    assert len(result.slides[0].images) >= 1
    img = result.slides[0].images[0]
    assert img.slide_number == 1
    assert img.image_index >= 1
    assert img.data is not None
    assert img.mime_type in ["image/png", "image/jpeg"]


def test_parsed_slides_schema():
    content = (FIXTURES_DIR / "test.pptx").read_bytes()

    result = parse_pptx(content)

    for slide in result.slides:
        assert isinstance(slide.number, int)
        assert isinstance(slide.text, str)
        assert slide.notes is None or isinstance(slide.notes, str)
        assert isinstance(slide.images, list)
        for img in slide.images:
            assert isinstance(img.data, bytes)
            assert isinstance(img.mime_type, str)
            assert isinstance(img.slide_number, int)
            assert isinstance(img.image_index, int)
