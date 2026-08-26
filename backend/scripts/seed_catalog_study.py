"""Seed a visual QA study that covers the full canvas catalog."""

import asyncio
import sys
from datetime import UTC, datetime
from uuid import UUID, uuid4

from pydantic import TypeAdapter
from sqlalchemy import select

from app.canvas.sanitizer import sanitize_svg
from app.canvas.schemas import (
    AppendOperation,
    Block,
    IllustrationBlock,
    JobCompletion,
    PatchCommand,
    PatchOrigin,
    ReplaceOperation,
)
from app.canvas.service import apply_patch, queue_illustration
from app.core.database import async_session, engine
from app.core.dependencies import get_or_create_current_user
from app.core.wake_channel import InMemoryStudyEventBus
from app.studies.models import Study

BLOCK_ADAPTER = TypeAdapter(Block)
CATALOG_STUDY_TITLE = "Canvas block catalog visual QA"

# The drawn illustration is the one catalog state no other path can produce for a reviewer: the
# Composer may not author the block, the placeholder carries no markup, and running the real job
# costs a model call. Authored at the Illustrator's 440-unit safe width (agents/illustrator/prompts)
# so the figure renders it at one unit per pixel, which is what makes a scale defect visible here
# instead of only in production.
CATALOG_ILLUSTRATION_SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 440 200" role="img">'
    "<title>Diffusion as a crowd spreading out</title>"
    "<desc>Twelve people packed into a small room on the left and the same twelve spread evenly "
    "across an open plaza on the right, with an arrow pointing from one to the other.</desc>"
    '<defs><marker id="spread" markerWidth="9" markerHeight="9" refX="7" refY="3" orient="auto">'
    '<path class="ill-fill-b" d="M0 0 L7 3 L0 6 Z"/></marker></defs>'
    '<rect class="ill-panel ill-stroke" x="20" y="44" width="150" height="132" rx="10"'
    ' stroke-width="1.5"/>'
    '<rect class="ill-panel" x="210" y="44" width="210" height="132" rx="10"/>'
    '<circle class="ill-fill-a" cx="50" cy="74" r="10"/><circle class="ill-fill-a" cx="78" cy="74" r="10"/>'
    '<circle class="ill-fill-a" cx="106" cy="74" r="10"/><circle class="ill-fill-a" cx="134" cy="74" r="10"/>'
    '<circle class="ill-fill-a" cx="50" cy="108" r="10"/><circle class="ill-fill-a" cx="78" cy="108" r="10"/>'
    '<circle class="ill-fill-a" cx="106" cy="108" r="10"/>'
    '<circle class="ill-fill-a" cx="134" cy="108" r="10"/>'
    '<circle class="ill-fill-a" cx="50" cy="142" r="10"/><circle class="ill-fill-a" cx="78" cy="142" r="10"/>'
    '<circle class="ill-fill-a" cx="106" cy="142" r="10"/>'
    '<circle class="ill-fill-a" cx="134" cy="142" r="10"/>'
    '<line class="ill-stroke-b" x1="178" y1="110" x2="202" y2="110" stroke-width="2"'
    ' marker-end="url(#spread)"/>'
    '<circle class="ill-fill-b-soft" cx="238" cy="72" r="10"/>'
    '<circle class="ill-fill-b-soft" cx="286" cy="62" r="10"/>'
    '<circle class="ill-fill-b-soft" cx="338" cy="78" r="10"/>'
    '<circle class="ill-fill-b-soft" cx="390" cy="66" r="10"/>'
    '<circle class="ill-fill-b-soft" cx="226" cy="116" r="10"/>'
    '<circle class="ill-fill-b-soft" cx="274" cy="104" r="10"/>'
    '<circle class="ill-fill-b-soft" cx="326" cy="130" r="10"/>'
    '<circle class="ill-fill-b-soft" cx="378" cy="112" r="10"/>'
    '<circle class="ill-fill-b-soft" cx="250" cy="158" r="10"/>'
    '<circle class="ill-fill-b-soft" cx="302" cy="148" r="10"/>'
    '<circle class="ill-fill-b-soft" cx="352" cy="160" r="10"/>'
    '<circle class="ill-fill-b-soft" cx="400" cy="142" r="10"/>'
    '<text class="ill-text" x="95" y="34" font-size="15" text-anchor="middle">Crowded room</text>'
    '<text class="ill-text" x="315" y="34" font-size="15" text-anchor="middle">Open plaza</text>'
    '<text class="ill-text-muted" x="220" y="192" font-size="13" text-anchor="middle">'
    "Same twelve people, more room each</text>"
    "</svg>"
)

BLOCK_PAYLOADS: tuple[dict[str, object], ...] = (
    {"type": "heading", "level": 1, "text": "Canvas block catalog"},
    {
        "type": "text",
        "style": "lead",
        "content": "This study exercises every authored block payload in the catalog.",
    },
    {
        "type": "callout",
        "variant": "tip",
        "title": "Visual QA",
        "content": "Check this study in both light and dark themes.",
    },
    {
        "type": "key_points",
        "title": "What to inspect",
        "items": [
            {"text": "Each block has a dedicated renderer."},
            {"text": "The chart receives sampled numeric points."},
            {"text": "The flow has enough structure for automatic layout."},
        ],
    },
    {
        "type": "table",
        "title": "Renderer responsibilities",
        "columns": ["Block", "Primary job", "Visual check"],
        "rows": [
            {"cells": ["Chart", "Show quantities", "Axes and sampled series"]},
            {"cells": ["Flow", "Show structure", "Laid-out nodes and edges"]},
            {"cells": ["Quiz", "Practice retrieval", "Question affordance"]},
        ],
    },
    {
        "type": "comparison",
        "title": "Two teaching motions",
        "layout": "cards",
        "columns": [
            {
                "label": "Explain",
                "items": [
                    {"dimension": "Goal", "value": "Build a mental model"},
                    {"dimension": "Typical block", "value": "Text or formula"},
                ],
            },
            {
                "label": "Practice",
                "items": [
                    {"dimension": "Goal", "value": "Retrieve and test"},
                    {"dimension": "Typical block", "value": "Quiz or prediction"},
                ],
            },
        ],
    },
    {
        "type": "timeline",
        "title": "A durable canvas patch",
        "orientation": "horizontal",
        "steps": [
            {"label": "Validate", "description": "Check the discriminated block payload."},
            {"label": "Commit", "description": "Persist the patch and version the canvas."},
            {"label": "Stream", "description": "Emit the committed event to the study."},
        ],
    },
    {
        "type": "chart",
        "title": "A function chart sampled on the server",
        "chart_type": "function",
        "x_label": "x",
        "y_label": "x squared minus one",
        "series": [
            {
                "label": "y = x² - 1",
                "expression": "x ** 2 - 1",
                "domain": {"start": -3, "end": 3, "samples": 25},
            }
        ],
    },
    {
        "type": "formula",
        "latex": r"E = mc^2",
        "description": "Mass-energy equivalence.",
        "variables": [
            {"symbol": "E", "meaning": "Energy"},
            {"symbol": "m", "meaning": "Mass"},
            {"symbol": "c", "meaning": "Speed of light"},
        ],
    },
    {
        "type": "code",
        "language": "python",
        "title": "A small pure function",
        "code": "def square(value: float) -> float:\n    return value * value\n",
        "explanation": "The same input always produces the same output.",
    },
    {
        "type": "image",
        "url": (
            "data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 640 240'%3E"
            "%3Crect width='640' height='240' fill='%230ea5e9'/%3E%3C/svg%3E"
        ),
        "alt_text": "A blue source-material image placeholder.",
        "explanation": "An image renderer preserves its caption and alt text.",
    },
    {
        "type": "flow",
        "title": "From learner request to canvas",
        "flow_type": "pipeline",
        "nodes": [
            {"id": "request", "label": "Learner request", "style": "highlight", "group": "Input"},
            {"id": "tutor", "label": "Tutor", "group": "Reasoning"},
            {"id": "composer", "label": "Composer", "group": "Reasoning"},
            {"id": "validate", "label": "Validate patch", "group": "Persistence"},
            {"id": "commit", "label": "Commit event", "group": "Persistence"},
            {"id": "canvas", "label": "Canvas", "style": "highlight", "group": "Output"},
        ],
        "edges": [
            {"source": "request", "target": "tutor", "style": "solid"},
            {"source": "tutor", "target": "composer", "style": "animated"},
            {"source": "composer", "target": "validate", "style": "solid"},
            {"source": "validate", "target": "commit", "style": "solid"},
            {"source": "commit", "target": "canvas", "style": "dashed"},
        ],
    },
    {
        "type": "illustration",
        "title": "Diffusion as a crowd spreading out",
        "alt_text": "People spreading from a crowded doorway into an open plaza.",
        "description": "A drawn illustration, swapped in by the job that sanitizes its SVG.",
    },
    {
        "type": "quiz",
        "quiz_type": "multiple_choice",
        "question": "Which block best shows a branching process?",
        "options": ["Timeline", "Flow", "Table"],
        "correct_answer": "Flow",
        "explanation": "Flows represent branching and cyclic structure.",
    },
    {
        "type": "quiz",
        "quiz_type": "true_false",
        "question": "A chart expression is evaluated in the browser.",
        "correct_answer": "false",
        "explanation": "Expressions are sampled into numeric points on the server.",
    },
    {
        "type": "quiz",
        "quiz_type": "fill_blank",
        "question": "A canvas patch must be committed before it is ________.",
        "correct_answer": "streamed",
        "explanation": "Streaming is a persistence protocol.",
    },
    {
        "type": "quiz",
        "quiz_type": "open",
        "question": "In your own words, when would you choose a comparison over a table?",
        "explanation": "Explain your reasoning in the chat.",
    },
    {
        "type": "predict_reveal",
        "question": "What happens if a patch uses an old canvas version?",
        "hint": "Think about optimistic concurrency.",
        "answer": "The service rejects it as stale so the caller can inspect and retry.",
    },
    {
        "type": "worked_example",
        "title": "Sampling a safe function chart",
        "problem": "Show y = x² - 1 without evaluating arbitrary code in the browser.",
        "subgoals": [
            {
                "label": "Validate the expression",
                "steps": [
                    {
                        "action": "Allow only numeric constants, x, and arithmetic operators.",
                        "reasoning": "The AST allowlist rejects calls and attribute access.",
                    }
                ],
            },
            {
                "label": "Sample bounded points",
                "steps": [
                    {
                        "action": "Evaluate the expression at 25 finite domain values.",
                        "reasoning": "The renderer receives numeric series only.",
                    }
                ],
            },
        ],
        "takeaway": "Validation and sampling happen before persistence.",
    },
    {
        "type": "misconception",
        "title": "A list is always enough for a process",
        "wrong": "Use a timeline whenever steps are involved.",
        "why_wrong": "Timelines lose branches, loops, and relationships between steps.",
        "correct": "Use a flow when the process branches, cycles, or has explicit connections.",
    },
    {
        "type": "analogy",
        "title": "A canvas patch is a bank transfer",
        "base_domain": "Bank transfer",
        "target_domain": "Canvas patch",
        "mappings": [
            {"base": "Transaction", "target": "Patch command"},
            {"base": "Ledger entry", "target": "Run event"},
            {"base": "Account balance", "target": "Canvas version"},
        ],
        "breaks": "A canvas version tracks document changes, not money.",
    },
    {
        "type": "plan",
        "title": "Catalog visual QA plan",
        "items": [
            {
                "item_key": "review-light",
                "title": "Review light theme",
                "objective": "Confirm contrast, spacing, and hierarchy.",
                "status": "not_started",
            },
            {
                "item_key": "review-dark",
                "title": "Review dark theme",
                "objective": "Confirm every block keeps token-based contrast.",
                "status": "in_progress",
            },
            {
                "item_key": "record-result",
                "title": "Record the visual pass",
                "objective": "Capture any renderer regressions for follow-up.",
                "status": "covered",
            },
        ],
    },
)


async def _create_study() -> UUID:
    async with async_session() as session, session.begin():
        user = await get_or_create_current_user(session)
        study = Study(
            user_id=user.id,
            title=CATALOG_STUDY_TITLE,
            language="en",
            canvas_version=0,
            last_activity_at=datetime.now(UTC),
        )
        session.add(study)
        await session.flush()
        return study.id


# The service reserves some block types for the origin that really produces them, so a fixture that
# committed the whole catalog as one composer patch stopped working the moment those guards landed
# -- silently, because no test runs a seed script. Each type is seeded under the origin that would
# author it for real, which is also what keeps this fixture honest as a QA surface.
BLOCK_ORIGINS: dict[str, PatchOrigin] = {"plan": "plan_projection"}
DEFAULT_ORIGIN: PatchOrigin = "composer"

# image is authorable by nobody: the block type is in the spec's canvas enum, but no path routes a
# stored source asset into a brief, so the service refuses it from every origin rather than let a
# model invent a url. It leaves the catalog until an asset id can be cited.
#
# illustration is not appendable either -- it exists only as a placeholder the queue drops and a job
# swaps. Both are lifted out of the straight append and the illustration is seeded through that real
# two-step below, so the renderer still has a fixture to be judged on.
UNSEEDABLE = frozenset({"image", "illustration"})


async def _apply_catalog(study_id: UUID) -> None:
    blocks = [
        block
        for payload in BLOCK_PAYLOADS
        if (block := BLOCK_ADAPTER.validate_python(payload)).type not in UNSEEDABLE
    ]
    expected = len({payload["type"] for payload in BLOCK_PAYLOADS}) - len(UNSEEDABLE)
    if len({block.type for block in blocks}) != expected:
        raise RuntimeError(f"catalog seed must cover exactly {expected} block types")

    wake_channel = InMemoryStudyEventBus()
    canvas_version = 0
    start = 0
    while start < len(blocks):
        origin = BLOCK_ORIGINS.get(blocks[start].type, DEFAULT_ORIGIN)
        batch: list[Block] = []
        while start < len(blocks) and len(batch) < 3:
            if BLOCK_ORIGINS.get(blocks[start].type, DEFAULT_ORIGIN) != origin:
                break
            batch.append(blocks[start])
            start += 1
        command = PatchCommand(
            command_id=uuid4(),
            study_id=study_id,
            origin=origin,
            expected_canvas_version=canvas_version,
            operations=(AppendOperation(blocks=tuple(batch)),),
        )
        async with async_session() as session:
            result = await apply_patch(command, session=session, wake_channel=wake_channel)
        canvas_version = result.canvas_version


async def _apply_illustration(study_id: UUID) -> None:
    """Seed the illustration the way the pipeline makes one: queue a placeholder, then swap it."""
    payload = next(item for item in BLOCK_PAYLOADS if item["type"] == "illustration")
    placeholder = BLOCK_ADAPTER.validate_python({**payload, "svg": None})
    assert isinstance(placeholder, IllustrationBlock)
    wake_channel = InMemoryStudyEventBus()

    async with async_session() as session:
        canvas_version = await session.scalar(select(Study.canvas_version).where(Study.id == study_id))
    assert canvas_version is not None

    # queue_illustration opens its own transaction, so it needs a session that has not started one.
    async with async_session() as session:
        queued = await queue_illustration(
            command_id=uuid4(),
            study_id=study_id,
            run_id=None,
            expected_canvas_version=canvas_version,
            placeholder=placeholder,
            request={"brief": "catalog fixture", "style": "diagram"},
            session=session,
            wake_channel=wake_channel,
        )

    # Namespaced by block id exactly as PydanticIllustrationExecutor does, so the fixture is rejected
    # here if it ever drifts outside the §A6 allowlist rather than landing unrenderable on the canvas.
    svg = sanitize_svg(CATALOG_ILLUSTRATION_SVG, namespace=queued.block_id.hex)
    drawn = BLOCK_ADAPTER.validate_python({**payload, "svg": svg})

    command = PatchCommand(
        command_id=uuid4(),
        study_id=study_id,
        run_id=None,
        origin="job",
        expected_canvas_version=queued.canvas_version,
        operations=(
            ReplaceOperation(
                block_id=queued.block_id,
                expected_revision=queued.block_revision,
                block=drawn,
            ),
        ),
        job_completion=JobCompletion(job_id=queued.job_id, outcome="succeeded"),
    )
    async with async_session() as session:
        await apply_patch(command, session=session, wake_channel=wake_channel)


async def seed_catalog_study() -> str:
    try:
        study_id = await _create_study()
        await _apply_catalog(study_id)
        await _apply_illustration(study_id)
        return f"/studies/{study_id}"
    finally:
        await engine.dispose()


def main() -> None:
    study_path = asyncio.run(seed_catalog_study())
    sys.stdout.write(f"{study_path}\n")


if __name__ == "__main__":
    main()
