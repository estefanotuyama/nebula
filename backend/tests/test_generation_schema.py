"""Schema-level guarantees for what we send to LLM providers.

Both supported worker providers (OpenAI strict tool-calling, DeepSeek strict
tool-calling) require the same structural shape: ``anyOf`` only (no
``oneOf`` / ``discriminator``), ``strict: true``, and (when emitted by
``pydantic_function_tool``) ``additionalProperties: false`` plus every
property listed in ``required``.

The orchestrator-worker pipeline narrows the surface area: each worker uses
*one* block class as its response schema (no union, no array). These tests
fail fast at unit-test time if any class drifts toward a shape the provider
would reject.
"""

import json

import pytest
from openai import pydantic_function_tool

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
def test_worker_schema_buildable_as_pydantic_function_tool(block_type):
    """Each block class must remain wrappable as a strict OpenAI/DeepSeek tool
    — the shape Pydantic AI's structured output relies on under the hood.
    ``pydantic_function_tool`` is used here as a proxy: it tightens the schema
    (adds ``strict: true``, marks every property required, sets
    ``additionalProperties: false``) and raises if the model can't be made
    strict-compatible. Catches drift before we burn a real API call."""
    schema_cls = SCHEMA_BY_TYPE[block_type]
    tool = pydantic_function_tool(schema_cls, name=schema_cls.__name__)
    assert tool["type"] == "function"
    assert tool["function"]["name"] == schema_cls.__name__
    assert tool["function"]["strict"] is True


def test_study_content_schema_has_no_discriminator():
    """StudyContent is the persisted shape (not a generation response schema),
    but it's loaded back at runtime — keep the same guarantee."""
    s = _schema_json(StudyContent)
    assert "discriminator" not in s
    assert '"oneOf"' not in s


def test_study_outline_schema_has_no_disallowed_keys():
    """The planner uses StudyOutline as its OpenAI Structured Outputs
    response_format. OpenAI strict mode also rejects ``oneOf`` (it allows
    only ``anyOf``); keep the structural guarantee even though the planner
    no longer goes through google-genai (Gemini's grammar compiler couldn't
    handle the nested-array + literal-enum shape — see app/learn/planner.py)."""
    s = _schema_json(StudyOutline)
    assert "discriminator" not in s
    assert '"oneOf"' not in s
