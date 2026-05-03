from __future__ import annotations

from app.generation.schemas import HeadingBlock, StudyContent


def normalize_study_content(content: StudyContent) -> StudyContent:
    """Repair generated content shape before strict validation and storage."""
    blocks = list(content.blocks)

    if not _has_outline_heading(content):
        source_slides = _earliest_source_slides(content)
        if source_slides:
            blocks.insert(
                0,
                HeadingBlock(
                    id=_unique_id({block.id for block in blocks}),
                    source_slides=source_slides,
                    order=1,
                    level="1",
                    text=content.title.strip() or "Study outline",
                    color="slate",
                ),
            )

    for order, block in enumerate(blocks, start=1):
        block.order = order

    return content.model_copy(update={"blocks": blocks})


def normalize_topic_source_markers(content: StudyContent) -> StudyContent:
    """Use the virtual source marker required by the shared block schema."""
    blocks = [
        block.model_copy(update={"source_slides": [1]}) for block in content.blocks
    ]
    return content.model_copy(update={"blocks": blocks})


def _has_outline_heading(content: StudyContent) -> bool:
    return any(
        block.type == "heading" and block.level in {"1", "2"}
        for block in content.blocks
    )


def _earliest_source_slides(content: StudyContent) -> list[int]:
    slide_numbers = [
        slide_number for block in content.blocks for slide_number in block.source_slides
    ]
    return [min(slide_numbers)] if slide_numbers else []


def _unique_id(existing_ids: set[str]) -> str:
    base_id = "outline_heading"
    if base_id not in existing_ids:
        return base_id

    suffix = 2
    while f"{base_id}_{suffix}" in existing_ids:
        suffix += 1
    return f"{base_id}_{suffix}"
