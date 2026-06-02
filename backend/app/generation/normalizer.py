from __future__ import annotations

from app.generation.schemas import HeadingBlock, StudyContent


def normalize_study_content(content: StudyContent) -> StudyContent:
    """Repair generated content shape before strict validation and storage."""
    blocks = list(content.blocks)

    if not _starts_with_outline_heading(content):
        blocks.insert(
            0,
            HeadingBlock(
                id=_unique_id({block.id for block in blocks}),
                source_slides=_earliest_source_slides(content),
                order=1,
                level="1",
                text=content.title.strip() or "Study outline",
                color="slate",
            ),
        )

    for order, block in enumerate(blocks, start=1):
        block.order = order

    return content.model_copy(update={"blocks": blocks})


def _starts_with_outline_heading(content: StudyContent) -> bool:
    """True only when the FIRST block is a level-1/2 heading.

    Checking position (not mere existence) ensures the study opens with its
    title heading — a level-1/2 heading buried mid-document would otherwise
    suppress the synthetic leading heading and leave a headless intro.
    """
    if not content.blocks:
        return False
    first = content.blocks[0]
    return first.type == "heading" and first.level in {"1", "2"}


def _earliest_source_slides(content: StudyContent) -> list[int] | None:
    """Earliest source slide across blocks, or None for topic studies."""
    slide_numbers = [slide_number for block in content.blocks for slide_number in (block.source_slides or [])]
    return [min(slide_numbers)] if slide_numbers else None


def _unique_id(existing_ids: set[str]) -> str:
    base_id = "outline_heading"
    if base_id not in existing_ids:
        return base_id

    suffix = 2
    while f"{base_id}_{suffix}" in existing_ids:
        suffix += 1
    return f"{base_id}_{suffix}"
