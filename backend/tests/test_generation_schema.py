"""Schema-level guarantees for what we send to Gemini.

google-genai's `Schema` model (Pydantic) forbids `oneOf` and `discriminator`
keys — only `anyOf` is accepted for unions. If our Pydantic models ever emit
those keys again, every section render will fail at API-call time with
"Extra inputs are not permitted" before a single token is generated.

These tests fail fast at unit-test time instead of in production.
"""

import json

from google.genai import types

from app.generation.schemas import SectionBlocks, StudyContent


def _schema_json(model_cls) -> str:
    return json.dumps(model_cls.model_json_schema())


def test_section_blocks_schema_has_no_discriminator():
    s = _schema_json(SectionBlocks)
    assert "discriminator" not in s
    assert '"oneOf"' not in s
    assert '"anyOf"' in s  # unions must still be expressible


def test_study_content_schema_has_no_discriminator():
    s = _schema_json(StudyContent)
    assert "discriminator" not in s
    assert '"oneOf"' not in s


def test_section_blocks_accepted_by_genai_schema():
    """google-genai validates response_schema at config-construction time."""
    types.GenerateContentConfig(
        response_mime_type="application/json",
        response_schema=SectionBlocks,
    )


def test_study_content_accepted_by_genai_schema():
    types.GenerateContentConfig(
        response_mime_type="application/json",
        response_schema=StudyContent,
    )
