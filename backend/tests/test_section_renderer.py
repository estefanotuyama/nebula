"""Orchestrator-level tests for the per-block worker pipeline.

These tests mock ``render_block`` (the worker dispatcher) to focus on
orchestration: how the orchestrator builds context, dispatches one worker per
planned block, auto-emits headings, and propagates sibling briefs.

End-to-end worker tests (driving the agent via Pydantic AI ``TestModel`` /
``FunctionModel``) live in ``test_workers.py``.
"""

from unittest.mock import AsyncMock, patch

import pytest

from app.core.exceptions import GenerationError
from app.generation.schemas import HeadingBlock, TextBlock
from app.generation.section_renderer import (
    generate_preamble_blocks,
    generate_section_blocks,
)
from app.learn.schemas import OutlineSection, PlannedBlock, StudyOutline


def _planned(block_type: str, brief: str) -> PlannedBlock:
    return PlannedBlock(type=block_type, brief=brief)


def _outline(
    section_count: int = 1,
    preamble: list[PlannedBlock] | None = None,
    section_blocks: list[PlannedBlock] | None = None,
) -> StudyOutline:
    return StudyOutline(
        title="Sample",
        scope_summary="Covers the basics.",
        core_insight="The one insight.",
        prerequisites=[],
        preamble_blocks=preamble or [_planned("text", "Lead: frame the topic.")],
        sections=[
            OutlineSection(
                heading=f"Section {i + 1}",
                color="cyan",
                learning_goal="Learn it.",
                concepts=["a", "b"],
                blocks=section_blocks or [_planned("text", "Cover the core idea.")],
            )
            for i in range(section_count)
        ],
        estimated_block_count=10,
    )


def _stub_text_block(content: str = "x") -> TextBlock:
    return TextBlock(id="blk_tmp", order=1, content=content, style="default")


@pytest.mark.asyncio
async def test_generate_preamble_blocks_dispatches_one_worker_per_planned_block():
    preamble = [
        _planned("text", "Lead text."),
        _planned("key_points", "Three takeaways."),
        _planned("callout", "Define the core term."),
    ]
    outline = _outline(preamble=preamble)

    async def fake_render(plan, ctx):
        return _stub_text_block(content=plan.brief)

    with patch(
        "app.generation.section_renderer.render_block_group",
        new=AsyncMock(side_effect=lambda planned, ctx: [_stub_text_block(p.brief) for p in planned]),
    ) as mock_group:
        result = await generate_preamble_blocks(
            [{"role": "user", "content": "Teach me X"}],
            outline,
            "English",
        )

    assert len(result) == 3
    # render_block_group is called with the preamble plan + a preamble context
    # (no section_heading set).
    args, _ = mock_group.call_args
    planned_arg, ctx_arg = args
    assert [p.type for p in planned_arg] == ["text", "key_points", "callout"]
    assert ctx_arg.section_heading is None
    assert ctx_arg.study_title == "Sample"
    assert ctx_arg.language == "English"


@pytest.mark.asyncio
async def test_generate_section_blocks_auto_emits_heading_then_workers():
    outline = _outline(
        section_count=2,
        section_blocks=[
            _planned("text", "Explain the core idea."),
            _planned("key_points", "Summarize the three rules."),
        ],
    )

    async def fake_group(planned, _ctx):
        return [_stub_text_block(p.brief) for p in planned]

    with patch(
        "app.generation.section_renderer.render_block_group",
        new=AsyncMock(side_effect=fake_group),
    ):
        result = await generate_section_blocks(
            [{"role": "user", "content": "x"}],
            outline,
            section_index=1,
            language="en",
        )

    # First block is the synthesized heading; the rest come from workers.
    assert isinstance(result[0], HeadingBlock)
    assert result[0].text == "Section 2"
    assert result[0].color == "cyan"
    assert result[0].level == "1"
    assert len(result) == 3  # heading + 2 content blocks
    assert [b.content for b in result[1:]] == [  # type: ignore[attr-defined]
        "Explain the core idea.",
        "Summarize the three rules.",
    ]


@pytest.mark.asyncio
async def test_generate_section_blocks_rejects_out_of_range_index():
    outline = _outline(section_count=2)
    with pytest.raises(GenerationError) as exc_info:
        await generate_section_blocks(
            [{"role": "user", "content": "x"}],
            outline,
            section_index=5,
            language="en",
        )
    assert "out of range" in exc_info.value.message


@pytest.mark.asyncio
async def test_section_context_carries_section_metadata():
    """Per-section worker context exposes heading/learning_goal/concepts."""
    outline = _outline(section_count=1)
    captured: dict = {}

    async def fake_group(planned, ctx):
        captured["ctx"] = ctx
        return [_stub_text_block()]

    with patch(
        "app.generation.section_renderer.render_block_group",
        new=AsyncMock(side_effect=fake_group),
    ):
        await generate_section_blocks(
            [{"role": "user", "content": "x"}],
            outline,
            section_index=0,
            language="en",
        )

    ctx = captured["ctx"]
    assert ctx.section_heading == "Section 1"
    assert ctx.learning_goal == "Learn it."
    assert ctx.concepts == ["a", "b"]
    assert ctx.study_title == "Sample"
