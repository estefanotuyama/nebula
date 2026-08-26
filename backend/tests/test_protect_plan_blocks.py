from uuid import uuid4

import pytest

from app.canvas.models import CanvasBlock
from app.canvas.schemas import TextBlock
from app.canvas.service import _replace_row
from app.core.exceptions import BadRequestError


def test_replace_row_refuses_to_change_plan_block_type() -> None:
    """Plan blocks carry the learner consent surface and must not be convertible to other types."""
    plan_block = CanvasBlock(
        id=uuid4(),
        study_id=uuid4(),
        position=0,
        type="plan",
        revision=1,
        status="active",
        semantic_label="Learning plan",
        payload={
            "plan_id": None,
            "version": None,
            "status": "validated",
            "title": "Learning plan",
            "items": [
                {
                    "item_key": "intro",
                    "title": "Introduction",
                    "objective": "Learn the basics",
                    "status": "not_started",
                }
            ],
            "changes": [],
        },
        source_refs=None,
    )

    text_block = TextBlock(content="This should not replace the plan block.")

    with pytest.raises(BadRequestError, match="plan block"):
        _replace_row(plan_block, text_block)
