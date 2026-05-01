from __future__ import annotations

from app.generation.schemas import StudyContent


def validate_study_content(
    content: StudyContent,
    total_slides: int,
) -> list[str]:
    errors: list[str] = []

    if not content.blocks:
        errors.append("No blocks generated")
        return errors

    has_outline_heading = any(
        block.type == "heading" and block.level in {"1", "2"}
        for block in content.blocks
    )
    if not has_outline_heading:
        errors.append("No outline headings generated")

    seen_ids: set[str] = set()
    for block in content.blocks:
        if block.id in seen_ids:
            errors.append(f"Duplicate block id: {block.id}")
        seen_ids.add(block.id)

        for slide_num in block.source_slides:
            if slide_num < 1 or slide_num > total_slides:
                errors.append(
                    f"Block {block.id} references slide {slide_num}, "
                    f"but total is {total_slides}"
                )

    return errors
