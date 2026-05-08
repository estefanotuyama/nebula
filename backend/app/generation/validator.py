from __future__ import annotations

from typing import Literal

from app.generation.schemas import StudyContent


def validate_study_content(
    content: StudyContent,
    source_type: Literal["file", "topic"],
    total_slides: int | None = None,
) -> list[str]:
    """Validate generated content prior to persistence.

    For ``source_type='file'``, every block must carry ``source_slides`` and the
    referenced slide numbers must lie within ``[1, total_slides]``. For
    ``source_type='topic'``, ``source_slides`` is ignored entirely.
    """
    errors: list[str] = []

    if not content.blocks:
        errors.append("No blocks generated")
        return errors

    has_outline_heading = any(
        block.type == "heading" and block.level in {"1", "2"} for block in content.blocks
    )
    if not has_outline_heading:
        errors.append("No outline headings generated")

    if source_type == "file" and total_slides is None:
        raise ValueError("total_slides is required for file-sourced studies")

    seen_ids: set[str] = set()
    for block in content.blocks:
        if block.id in seen_ids:
            errors.append(f"Duplicate block id: {block.id}")
        seen_ids.add(block.id)

        if source_type == "file":
            if block.source_slides is None:
                errors.append(f"Block {block.id} missing source_slides")
                continue
            assert total_slides is not None  # narrowed by check above
            for slide_num in block.source_slides:
                if slide_num < 1 or slide_num > total_slides:
                    errors.append(
                        f"Block {block.id} references slide {slide_num}, but total is {total_slides}"
                    )

    return errors
