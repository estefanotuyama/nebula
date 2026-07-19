from copy import deepcopy

import pytest
from pydantic import TypeAdapter, ValidationError

from app.canvas.charting import MAX_CHART_POINTS
from app.canvas.schemas import Block, ChartBlock

BLOCK_ADAPTER = TypeAdapter(Block)
CATALOG_TYPES = {
    "heading",
    "text",
    "callout",
    "key_points",
    "table",
    "comparison",
    "timeline",
    "chart",
    "formula",
    "code",
    "image",
    "flow",
    "illustration",
    "quiz",
    "predict_reveal",
    "worked_example",
    "misconception",
    "analogy",
    "plan",
}

VALID_BLOCKS = (
    {"type": "heading", "level": 1, "text": "Foundations"},
    {"type": "text", "content": "A concise explanation.", "style": "default"},
    {"type": "callout", "variant": "definition", "content": "A definition."},
    {"type": "key_points", "items": [{"text": "One key point."}]},
    {
        "type": "table",
        "columns": ["Term", "Meaning"],
        "rows": [{"cells": ["Lock", "Guards a resource"]}],
    },
    {
        "type": "comparison",
        "columns": [
            {"label": "Mutex", "items": [{"dimension": "Scope", "value": "One process"}]},
            {"label": "Semaphore", "items": [{"dimension": "Scope", "value": "Many permits"}]},
        ],
    },
    {
        "type": "timeline",
        "steps": [
            {"label": "Request", "description": "Ask for access."},
            {"label": "Grant", "description": "Receive access."},
        ],
    },
    {
        "type": "chart",
        "chart_type": "function",
        "series": [
            {
                "label": "Square",
                "expression": "x ** 2",
                "domain": {"start": 0, "end": 2, "samples": 3},
            }
        ],
    },
    {
        "type": "formula",
        "latex": "E = mc^2",
        "variables": [{"symbol": "m", "meaning": "mass"}],
    },
    {"type": "code", "language": "python", "code": "print('hello')"},
    {"type": "image", "url": "/assets/diagram.png", "alt_text": "A pipeline diagram"},
    {
        "type": "flow",
        "flow_type": "process",
        "nodes": [{"id": "start", "label": "Start"}, {"id": "end", "label": "End"}],
        "edges": [{"source": "start", "target": "end"}],
    },
    {
        "type": "illustration",
        "title": "Diffusion",
        "alt_text": "Particles spreading",
        "description": "A visual metaphor.",
    },
    {
        "type": "quiz",
        "question": "Which lock has one owner?",
        "quiz_type": "multiple_choice",
        "options": ["Mutex", "Semaphore"],
        "correct_answer": "Mutex",
        "explanation": "A mutex has one owner.",
    },
    {"type": "predict_reveal", "question": "What happens next?", "answer": "The lock releases."},
    {
        "type": "worked_example",
        "title": "Acquire a lock",
        "problem": "Protect a counter.",
        "subgoals": [{"label": "Acquire", "steps": [{"action": "Lock", "reasoning": "Exclude writers."}]}],
        "takeaway": "Protect the invariant.",
    },
    {
        "type": "misconception",
        "title": "Locks eliminate all bugs",
        "wrong": "One lock fixes concurrency.",
        "why_wrong": "Ordering still matters.",
        "correct": "Protect each shared invariant.",
    },
    {
        "type": "analogy",
        "title": "A mutex as a key",
        "base_domain": "A key cabinet",
        "target_domain": "A critical section",
        "mappings": [{"base": "Key", "target": "Lock ownership"}],
        "breaks": "Threads do not physically hold keys.",
    },
    {
        "type": "plan",
        "title": "Concurrency plan",
        "items": [{"item_key": "locks", "title": "Locks", "objective": "Protect shared state"}],
    },
)

INVALID_BLOCKS = (
    {"type": "heading", "level": 4, "text": "Invalid level"},
    {"type": "text", "content": "   ", "style": "default"},
    {"type": "callout", "variant": "info", "content": "Not in the catalog"},
    {"type": "key_points", "items": []},
    {"type": "table", "columns": ["One", "Two"], "rows": [{"cells": ["Only one"]}]},
    {
        "type": "comparison",
        "columns": [{"label": "Only", "items": [{"dimension": "Scope", "value": "One"}]}],
    },
    {"type": "timeline", "steps": [{"label": "Only", "description": "One step"}]},
    {"type": "chart", "chart_type": "line", "series": []},
    {"type": "formula", "latex": " "},
    {"type": "code", "language": "python", "code": "\n\t"},
    {"type": "image", "url": " ", "alt_text": "Missing source"},
    {
        "type": "flow",
        "flow_type": "process",
        "nodes": [{"id": "same", "label": "First"}, {"id": "same", "label": "Second"}],
        "edges": [],
    },
    {"type": "illustration", "title": "", "alt_text": "Alt", "description": "Description"},
    {"type": "quiz", "question": "Pick", "quiz_type": "multiple_choice", "options": ["One"]},
    {"type": "predict_reveal", "question": "Predict", "answer": " "},
    {
        "type": "worked_example",
        "title": "Example",
        "problem": "Problem",
        "subgoals": [],
        "takeaway": "Takeaway",
    },
    {"type": "misconception", "title": "Mistake", "wrong": "", "why_wrong": "Why", "correct": "Correct"},
    {
        "type": "analogy",
        "title": "Analogy",
        "base_domain": "Base",
        "target_domain": "Target",
        "mappings": [],
        "breaks": "Break",
    },
    {
        "type": "plan",
        "title": "Plan",
        "items": [
            {"item_key": "same", "title": "One", "objective": "One"},
            {"item_key": "same", "title": "Two", "objective": "Two"},
        ],
    },
)


@pytest.mark.parametrize("payload", VALID_BLOCKS, ids=[payload["type"] for payload in VALID_BLOCKS])
def test_every_catalog_block_accepts_a_valid_payload(payload: dict[str, object]) -> None:
    block = BLOCK_ADAPTER.validate_python(payload)

    assert block.type == payload["type"]


def test_block_union_matches_the_exact_catalog() -> None:
    schema = BLOCK_ADAPTER.json_schema()
    discriminator = schema["discriminator"]
    assert isinstance(discriminator, dict)
    mapping = discriminator["mapping"]
    assert isinstance(mapping, dict)

    assert set(mapping) == CATALOG_TYPES


@pytest.mark.parametrize("payload", INVALID_BLOCKS, ids=[payload["type"] for payload in INVALID_BLOCKS])
def test_every_catalog_block_rejects_an_invalid_payload(payload: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        BLOCK_ADAPTER.validate_python(payload)


def test_chart_expression_is_sampled_to_bounded_numeric_points_before_persistence() -> None:
    chart = ChartBlock.model_validate(deepcopy(VALID_BLOCKS[7]))
    series = chart.series[0]

    assert [(point.x, point.y) for point in series.points or ()] == [(0.0, 0.0), (1.0, 1.0), (2.0, 4.0)]
    assert series.expression == "x ** 2"


@pytest.mark.parametrize("expression", ("abs(x)", "x.real", "x.__class__"))
def test_chart_expression_rejects_calls_attributes_and_dunder_tricks(expression: str) -> None:
    payload = deepcopy(VALID_BLOCKS[7])
    series = payload["series"]
    assert isinstance(series, list)
    series[0]["expression"] = expression

    with pytest.raises(ValidationError):
        ChartBlock.model_validate(payload)


def test_chart_rejects_an_oversized_numeric_series() -> None:
    payload = {
        "type": "chart",
        "chart_type": "line",
        "series": [
            {
                "label": "Too many",
                "points": [{"x": index, "y": index} for index in range(MAX_CHART_POINTS + 1)],
            }
        ],
    }

    with pytest.raises(ValidationError):
        ChartBlock.model_validate(payload)
