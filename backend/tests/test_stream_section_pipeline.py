from unittest.mock import AsyncMock, patch

import pytest

from app.generation.schemas import HeadingBlock, TextBlock
from app.learn.schemas import OutlineSection, PlannedBlock, StudyOutline
from app.studies.stream import _render_topic_by_sections, _renumber_blocks


def _outline(section_count: int) -> StudyOutline:
    return StudyOutline(
        title="Sample Study",
        scope_summary="A short scope.",
        core_insight="One insight.",
        prerequisites=[],
        preamble_blocks=[PlannedBlock(type="text", brief="Lead: frame the topic.")],
        sections=[
            OutlineSection(
                heading=f"Section {i + 1}",
                color="cyan",
                learning_goal="Learn.",
                concepts=["c"],
                blocks=[PlannedBlock(type="text", brief="Cover the load-bearing idea.")],
            )
            for i in range(section_count)
        ],
        estimated_block_count=20,
    )


def _heading(text: str) -> HeadingBlock:
    return HeadingBlock(
        id="blk_01",
        source_slides=[1],
        order=1,
        level="1",
        text=text,
        color="cyan",
    )


def _text(content: str, order: int = 2) -> TextBlock:
    return TextBlock(
        id=f"blk_{order:02d}",
        source_slides=[1],
        order=order,
        content=content,
        style="default",
    )


def test_renumber_blocks_assigns_sequential_ids():
    blocks = [_text("a"), _text("b"), _text("c")]
    out = _renumber_blocks(blocks)
    assert [b.id for b in out] == ["blk_01", "blk_02", "blk_03"]
    assert [b.order for b in out] == [1, 2, 3]


@pytest.mark.asyncio
async def test_render_topic_by_sections_merges_in_order():
    outline = _outline(section_count=3)
    transcript = [{"role": "user", "content": "Teach me X"}]

    preamble = [_text("Lead", order=1)]
    section_blocks = [
        [_heading("Section 1"), _text("S1 content")],
        [_heading("Section 2"), _text("S2 content")],
        [_heading("Section 3"), _text("S3 content")],
    ]

    progress_events: list[dict] = []

    class FakePublisher:
        async def publish(self, event):
            progress_events.append(event)

    publisher = FakePublisher()

    async def fake_preamble(*_args, **_kwargs):
        return preamble

    async def fake_section(_transcript, _outline, idx, _language):
        return section_blocks[idx]

    with (
        patch(
            "app.studies.stream.generate_preamble_blocks",
            new=AsyncMock(side_effect=fake_preamble),
        ),
        patch(
            "app.studies.stream.generate_section_blocks",
            new=AsyncMock(side_effect=fake_section),
        ),
    ):
        result = await _render_topic_by_sections(transcript, outline, "English", publisher)

    assert result.title == "Sample Study"
    assert result.summary == "A short scope."
    # 1 preamble + 3 sections * 2 blocks each = 7 blocks
    assert len(result.blocks) == 7
    # IDs and orders are sequential post-merge
    assert [b.id for b in result.blocks] == [
        "blk_01",
        "blk_02",
        "blk_03",
        "blk_04",
        "blk_05",
        "blk_06",
        "blk_07",
    ]
    # Section order preserved
    headings = [b.text for b in result.blocks if isinstance(b, HeadingBlock)]
    assert headings == ["Section 1", "Section 2", "Section 3"]
    # Per-part progress events emitted (4 parts: preamble + 3 sections)
    progress_pcts = [e["data"] for e in progress_events if "Rendered" in e["data"]]
    assert len(progress_pcts) == 4


@pytest.mark.asyncio
async def test_render_topic_by_sections_fails_when_all_blocks_degraded():
    """If every worker block degraded (provider down), the study must fail loud
    instead of shipping an all-placeholder study."""
    from app.core.exceptions import GenerationError
    from app.generation.workers import DEGRADED_BLOCK_ID

    outline = _outline(section_count=2)
    transcript = [{"role": "user", "content": "x"}]

    class FakePublisher:
        async def publish(self, event):
            pass

    def _degraded(content: str) -> TextBlock:
        return TextBlock(id=DEGRADED_BLOCK_ID, order=1, content=content, style="default")

    async def fake_preamble(*_args, **_kwargs):
        return [_degraded("brief")]

    async def fake_section(_transcript, _outline, idx, _language):
        return [_heading(f"Section {idx + 1}"), _degraded("brief")]

    with (
        patch(
            "app.studies.stream.generate_preamble_blocks",
            new=AsyncMock(side_effect=fake_preamble),
        ),
        patch(
            "app.studies.stream.generate_section_blocks",
            new=AsyncMock(side_effect=fake_section),
        ),
        pytest.raises(GenerationError, match="Every block failed"),
    ):
        await _render_topic_by_sections(transcript, outline, "en", FakePublisher())


@pytest.mark.asyncio
async def test_render_topic_by_sections_tolerates_partial_degradation():
    """Some degraded blocks is fine — only total degradation fails the study."""
    from app.generation.workers import DEGRADED_BLOCK_ID

    outline = _outline(section_count=2)
    transcript = [{"role": "user", "content": "x"}]

    class FakePublisher:
        async def publish(self, event):
            pass

    async def fake_preamble(*_args, **_kwargs):
        return [_text("Real lead", order=1)]

    async def fake_section(_transcript, _outline, idx, _language):
        degraded = TextBlock(id=DEGRADED_BLOCK_ID, order=1, content="brief", style="default")
        return [_heading(f"Section {idx + 1}"), degraded]

    with (
        patch(
            "app.studies.stream.generate_preamble_blocks",
            new=AsyncMock(side_effect=fake_preamble),
        ),
        patch(
            "app.studies.stream.generate_section_blocks",
            new=AsyncMock(side_effect=fake_section),
        ),
    ):
        result = await _render_topic_by_sections(transcript, outline, "en", FakePublisher())

    assert len(result.blocks) == 5  # 1 preamble + 2*(heading+block)


@pytest.mark.asyncio
async def test_render_topic_by_sections_aborts_on_section_failure():
    outline = _outline(section_count=3)
    transcript = [{"role": "user", "content": "x"}]

    class FakePublisher:
        async def publish(self, event):
            pass

    async def fake_preamble(*_args, **_kwargs):
        return [_text("Lead", order=1)]

    async def fake_section(_transcript, _outline, idx, _language):
        if idx == 1:
            raise RuntimeError("section 1 broke")
        return [_heading(f"Section {idx + 1}"), _text("ok")]

    with (
        patch(
            "app.studies.stream.generate_preamble_blocks",
            new=AsyncMock(side_effect=fake_preamble),
        ),
        patch(
            "app.studies.stream.generate_section_blocks",
            new=AsyncMock(side_effect=fake_section),
        ),
        pytest.raises(RuntimeError, match="section 1 broke"),
    ):
        await _render_topic_by_sections(transcript, outline, "en", FakePublisher())
