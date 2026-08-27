"""M4: completed means the whole composed segment is on the canvas, not merely no patch failures."""

from typing import Any

from pydantic_ai.messages import (
    ModelMessage,
    ModelRequest,
    ModelResponse,
    TextPart,
    ToolCallPart,
    ToolReturnPart,
)
from pydantic_ai.models.function import AgentInfo, FunctionModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.composer.schemas import CompositionReport
from app.agents.tutor.agent import tutor_agent
from app.canvas.models import CanvasBlock
from app.runs.executor import _tool_return_count
from tests.test_revise_path import (
    COMPLETION,
    _deps,
    _factory,
    _grounded_brief,
    _seed,
    _services,
)


def _composer_appending(count: int) -> FunctionModel:
    """Commit `count` blocks in one append, then emit a completed ComposerCompletion."""

    def composer_fn(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        if _tool_return_count(messages, "apply_canvas_patch") == 0:
            blocks: list[dict[str, Any]] = [
                {"type": "heading", "level": 1, "text": "A short segment"},
                {"type": "text", "content": "Only this much landed.", "style": "default"},
                {
                    "type": "key_points",
                    "title": "Keep",
                    "items": [{"text": "The rest of the arc is missing.", "icon": None}],
                },
            ][:count]
            return ModelResponse(
                parts=[
                    ToolCallPart(
                        tool_name="apply_canvas_patch",
                        tool_call_id="patch",
                        args={"operations": [{"op": "append", "blocks": blocks}]},
                    )
                ]
            )
        return ModelResponse(
            parts=[ToolCallPart(tool_name=info.output_tools[0].name, tool_call_id="done", args=COMPLETION)]
        )

    return FunctionModel(composer_fn)


ILLUSTRATION_QUEUE_ARGS = {
    "request": {
        "schema_version": 1,
        "title": "The core intuition",
        "alt_text": "An intuition diagram of the core idea.",
        "description": "A visual metaphor for the mechanism.",
        "intuition": "A ball rolling downhill.",
        "audience": {"level": "beginner", "language": "en"},
        "constraints": [],
    },
    "fallback": {
        "type": "text",
        "content": "The mechanism settles like a ball into its lowest point.",
        "style": "default",
    },
}


def _composer_appending_with_illustration() -> FunctionModel:
    """Commit two authored blocks, queue one illustration, then emit a completed ComposerCompletion."""

    def composer_fn(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        if _tool_return_count(messages, "apply_canvas_patch") == 0:
            return ModelResponse(
                parts=[
                    ToolCallPart(
                        tool_name="apply_canvas_patch",
                        tool_call_id="patch",
                        args={
                            "operations": [
                                {
                                    "op": "append",
                                    "blocks": [
                                        {"type": "heading", "level": 1, "text": "A short segment"},
                                        {
                                            "type": "text",
                                            "content": "The intuition is drawn, not written out.",
                                            "style": "default",
                                        },
                                    ],
                                }
                            ]
                        },
                    )
                ]
            )
        if _tool_return_count(messages, "queue_illustration") == 0:
            return ModelResponse(
                parts=[
                    ToolCallPart(
                        tool_name="queue_illustration",
                        tool_call_id="illustration",
                        args=ILLUSTRATION_QUEUE_ARGS,
                    )
                ]
            )
        return ModelResponse(
            parts=[ToolCallPart(tool_name=info.output_tools[0].name, tool_call_id="done", args=COMPLETION)]
        )

    return FunctionModel(composer_fn)


def _compose_report(messages: list[ModelMessage]) -> CompositionReport:
    for message in reversed(messages):
        if not isinstance(message, ModelRequest):
            continue
        for part in reversed(message.parts):
            if isinstance(part, ToolReturnPart) and part.tool_name == "compose_canvas":
                assert isinstance(part.content, CompositionReport)
                return part.content
    raise AssertionError("compose_canvas never returned")


async def test_an_undersized_append_is_never_reported_as_completed(
    db_session: AsyncSession, tmp_path
) -> None:
    """The Tutor is told only completed means the whole segment is on the canvas.

    For append, `_compose` currently sets completed whenever a composer patch landed and no
    patch failure was recorded. The brief's envelope is the application's only measure of
    "the whole segment"; a two-block landing against a three-to-five envelope is a short
    lesson with a success receipt. Parallel to incomplete_revision on the revise path.
    """
    factory = _factory(db_session)
    seed = await _seed(factory)
    services = _services(factory, tmp_path)
    reports: list[CompositionReport] = []

    def tutor_fn(messages: list[ModelMessage], _: AgentInfo) -> ModelResponse:
        if _tool_return_count(messages, "compose_canvas") == 0:
            return ModelResponse(
                parts=[
                    ToolCallPart(
                        tool_name="compose_canvas",
                        tool_call_id="c",
                        args={"brief": _grounded_brief("general_knowledge")},
                    )
                ]
            )
        reports.append(_compose_report(messages))
        return ModelResponse(parts=[TextPart("Handed off.")])

    await tutor_agent.run(
        "Teach me photosynthesis.",
        deps=_deps(seed, services, _composer_appending(2)),
        model=FunctionModel(tutor_fn),
    )

    assert reports
    report = reports[0]
    assert len(report.block_ids) == 2, "the two blocks that did land must still be named"
    assert report.status == "partial", (
        "two blocks against a three-block envelope is not a completed segment: "
        f"{report.status} / {report.failures}"
    )
    incomplete = next(failure for failure in report.failures if failure.code == "incomplete_segment")
    assert "compose_canvas" in incomplete.message, (
        f"the tool that finishes a short segment has to be nameable in it: {incomplete.message}"
    )
    assert "learner" in incomplete.message, (
        f"the other move is telling the learner which parts are not there: {incomplete.message}"
    )


async def test_a_queued_illustration_counts_toward_the_composition_envelope(
    db_session: AsyncSession, tmp_path
) -> None:
    """An intuition-heavy append is complete once the placeholder is on the canvas.

    `queue_illustration` is a first-class teaching move and writes a pending block, but it does not
    go through apply_canvas_patch. Two authored blocks plus that placeholder used to report
    incomplete_segment against a three-block envelope and invite a second append.
    """
    factory = _factory(db_session)
    seed = await _seed(factory)
    services = _services(factory, tmp_path)
    reports: list[CompositionReport] = []

    def tutor_fn(messages: list[ModelMessage], _: AgentInfo) -> ModelResponse:
        if _tool_return_count(messages, "compose_canvas") == 0:
            return ModelResponse(
                parts=[
                    ToolCallPart(
                        tool_name="compose_canvas",
                        tool_call_id="c",
                        args={"brief": _grounded_brief("general_knowledge")},
                    )
                ]
            )
        reports.append(_compose_report(messages))
        return ModelResponse(parts=[TextPart("Handed off.")])

    await tutor_agent.run(
        "Teach me photosynthesis.",
        deps=_deps(seed, services, _composer_appending_with_illustration()),
        model=FunctionModel(tutor_fn),
    )

    assert reports
    report = reports[0]
    async with factory() as session:
        illustration_id = await session.scalar(
            select(CanvasBlock.id).where(
                CanvasBlock.study_id == seed.study_id,
                CanvasBlock.type == "illustration",
            )
        )
    assert illustration_id is not None, "the Composer queued a placeholder that must exist on the canvas"
    assert illustration_id in report.block_ids, (
        f"the Tutor is handed the illustration that landed: {report.block_ids}"
    )
    assert len(report.block_ids) == 3, f"two authored blocks plus the illustration: {report.block_ids}"
    assert report.canvas_version == len(seed.block_ids) + 2, (
        "the illustration is a landing: the report version must include it, not stop at the authored patch"
    )
    assert report.status == "completed", (
        f"an intuition-heavy segment of three landed blocks is complete: {report.status} / {report.failures}"
    )
    assert all(failure.code != "incomplete_segment" for failure in report.failures)
