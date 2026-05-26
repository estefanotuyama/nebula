"""Schema-level guarantees for what we send to Gemini.

google-genai's ``Schema`` model (Pydantic) forbids ``oneOf`` and
``discriminator`` keys — only ``anyOf`` is accepted for unions. If our
Pydantic models ever emit those keys again, every render call would fail at
API-call time with "Extra inputs are not permitted" before a single token is
generated.

The orchestrator-worker pipeline narrows the surface area: each worker uses
*one* block class as its response schema (no union, no array). These tests
fail fast at unit-test time if any of those classes drifts back toward an
emit that google-genai rejects.
"""

import json

import pytest
from google.genai import types

from app.generation.schemas import StudyContent
from app.generation.workers import SCHEMA_BY_TYPE
from app.learn.schemas import StudyOutline


def _schema_json(model_cls) -> str:
    return json.dumps(model_cls.model_json_schema())


@pytest.mark.parametrize("block_type", sorted(SCHEMA_BY_TYPE.keys()))
def test_worker_schema_has_no_disallowed_keys(block_type):
    """Per-worker schemas must use anyOf only — no discriminator, no oneOf."""
    schema_cls = SCHEMA_BY_TYPE[block_type]
    s = _schema_json(schema_cls)
    assert "discriminator" not in s, f"{schema_cls.__name__} emits discriminator"
    assert '"oneOf"' not in s, f"{schema_cls.__name__} emits oneOf"


@pytest.mark.parametrize("block_type", sorted(SCHEMA_BY_TYPE.keys()))
def test_worker_schema_accepted_by_genai_config(block_type):
    """google-genai validates response_schema at config-construction time.

    If a worker schema ever drifts into emitting `oneOf` or `discriminator`,
    constructing the config raises here — long before we burn a real API call.
    """
    schema_cls = SCHEMA_BY_TYPE[block_type]
    types.GenerateContentConfig(
        response_mime_type="application/json",
        response_schema=schema_cls,
    )


def test_study_content_schema_has_no_discriminator():
    """StudyContent is the persisted shape (not a generation response schema),
    but it's loaded back at runtime — keep the same guarantee."""
    s = _schema_json(StudyContent)
    assert "discriminator" not in s
    assert '"oneOf"' not in s


def test_study_outline_schema_accepted_by_genai_config():
    """The planner uses StudyOutline as its response_schema. This catches
    the class of bug that surfaced after PR #84: a planner schema that
    constructs locally but produces "too many states for serving" at the
    Gemini compiler. Client-side construction is still a useful first gate
    (rejects oneOf/discriminator immediately) — but is NOT a guarantee
    against state explosion server-side; that needs a live smoke."""
    s = _schema_json(StudyOutline)
    assert "discriminator" not in s
    assert '"oneOf"' not in s
    types.GenerateContentConfig(
        response_mime_type="application/json",
        response_schema=StudyOutline,
    )
