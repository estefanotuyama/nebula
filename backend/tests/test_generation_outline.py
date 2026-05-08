import pytest

from app.generation.normalizer import normalize_study_content
from app.generation.schemas import (
    AnalogyBlock,
    HeadingBlock,
    PredictRevealBlock,
    StudyContent,
    TextBlock,
)
from app.generation.validator import validate_study_content


def test_heading_block_accepts_numeric_level_and_normalizes_to_string():
    content = StudyContent.model_validate(
        {
            "title": "Test",
            "summary": "Test summary",
            "blocks": [
                {
                    "type": "heading",
                    "id": "blk_01",
                    "source_slides": [1],
                    "order": 1,
                    "level": 1,
                    "text": "Intro",
                }
            ],
        }
    )

    assert content.blocks[0].type == "heading"
    assert content.blocks[0].level == "1"


def test_normalize_study_content_prepends_heading_when_outline_missing():
    content = StudyContent(
        title="Database Normalization",
        summary="How normalization reduces redundancy.",
        blocks=[
            TextBlock(
                id="blk_01",
                source_slides=[3],
                order=4,
                content="Normalization organizes tables around dependencies.",
            ),
            TextBlock(
                id="blk_02",
                source_slides=[2],
                order=7,
                content="Redundant data creates update anomalies.",
            ),
        ],
    )

    normalized = normalize_study_content(content)

    heading = normalized.blocks[0]
    assert heading.type == "heading"
    assert heading.id == "outline_heading"
    assert heading.level == "1"
    assert heading.text == "Database Normalization"
    assert heading.color == "slate"
    assert heading.source_slides == [2]
    assert [block.order for block in normalized.blocks] == [1, 2, 3]


def test_normalize_study_content_uses_unique_synthetic_heading_id():
    content = StudyContent(
        title="Indexes",
        summary="How indexes speed up lookup.",
        blocks=[
            TextBlock(
                id="outline_heading",
                source_slides=[1],
                order=1,
                content="Indexes avoid scanning every row.",
            ),
            TextBlock(
                id="outline_heading_2",
                source_slides=[2],
                order=2,
                content="B-trees keep values sorted.",
            ),
        ],
    )

    normalized = normalize_study_content(content)

    assert normalized.blocks[0].id == "outline_heading_3"
    assert [block.order for block in normalized.blocks] == [1, 2, 3]


def test_normalize_study_content_does_not_insert_when_outline_exists():
    content = StudyContent(
        title="Transactions",
        summary="How transactions protect consistency.",
        blocks=[
            HeadingBlock(
                id="blk_01",
                source_slides=[1],
                order=1,
                level="2",
                text="Atomicity",
            ),
            TextBlock(
                id="blk_02",
                source_slides=[2],
                order=2,
                content="Atomicity keeps partial writes from leaking.",
            ),
        ],
    )

    normalized = normalize_study_content(content)

    assert [block.id for block in normalized.blocks] == ["blk_01", "blk_02"]


def test_normalize_study_content_handles_topic_blocks_without_source_slides():
    content = StudyContent(
        title="TCP/IP",
        summary="How packets move across networks.",
        blocks=[
            TextBlock(
                id="blk_01",
                order=1,
                content="Packets carry destination addresses.",
            ),
        ],
    )

    normalized = normalize_study_content(content)

    heading = normalized.blocks[0]
    assert heading.type == "heading"
    assert heading.source_slides is None


def test_validate_study_content_requires_outline_heading_for_file_source():
    content = StudyContent(
        title="Details Only",
        summary="A study with only lower-level detail.",
        blocks=[
            HeadingBlock(
                id="blk_01",
                source_slides=[1],
                order=1,
                level="3",
                text="Implementation detail",
            )
        ],
    )

    assert validate_study_content(content, source_type="file", total_slides=1) == [
        "No outline headings generated"
    ]


def test_validate_study_content_file_source_requires_total_slides():
    content = StudyContent(
        title="x",
        summary="y",
        blocks=[HeadingBlock(id="blk_01", source_slides=[1], order=1, level="1", text="x")],
    )
    with pytest.raises(ValueError, match="total_slides is required"):
        validate_study_content(content, source_type="file", total_slides=None)


def test_validate_study_content_file_source_errors_on_missing_source_slides():
    content = StudyContent(
        title="Sorting",
        summary="x",
        blocks=[
            HeadingBlock(id="blk_01", source_slides=[1], order=1, level="1", text="Sorting"),
            TextBlock(id="blk_02", order=2, content="Sorting orders elements."),
        ],
    )

    errors = validate_study_content(content, source_type="file", total_slides=3)
    assert errors == ["Block blk_02 missing source_slides"]


def test_validate_study_content_topic_ignores_source_slides():
    content = StudyContent(
        title="TCP/IP",
        summary="How packets move across networks.",
        blocks=[
            HeadingBlock(id="blk_01", order=1, level="1", text="Packets and Routing"),
            AnalogyBlock(
                id="blk_02",
                order=2,
                title="Packets Are Like Addressed Envelopes",
                base_domain="Postal mail",
                target_domain="IP packets",
                mappings=[{"base": "Envelope address", "target": "Destination IP address"}],
                breaks="Networks route packets automatically; postal mail does not.",
            ),
            PredictRevealBlock(
                id="blk_03",
                order=3,
                question="What happens if a router does not know the destination?",
                hint="Think about forwarding tables.",
                answer="It forwards to a default route or drops the packet.",
            ),
        ],
    )

    assert validate_study_content(content, source_type="topic") == []


def test_normalized_content_passes_file_source_validation():
    content = StudyContent(
        title="Queues",
        summary="How queues order work.",
        blocks=[
            TextBlock(
                id="blk_01",
                source_slides=[1],
                order=1,
                content="A queue processes items first-in, first-out.",
            )
        ],
    )

    normalized = normalize_study_content(content)

    assert validate_study_content(normalized, source_type="file", total_slides=1) == []


def test_validate_study_content_file_source_flags_out_of_range_slide():
    content = StudyContent(
        title="Sorting",
        summary="x",
        blocks=[
            HeadingBlock(id="blk_01", source_slides=[1], order=1, level="1", text="Sorting"),
            TextBlock(
                id="blk_02",
                source_slides=[5],
                order=2,
                content="Quicksort partitions then recurses.",
            ),
        ],
    )

    errors = validate_study_content(content, source_type="file", total_slides=3)
    assert errors == ["Block blk_02 references slide 5, but total is 3"]
