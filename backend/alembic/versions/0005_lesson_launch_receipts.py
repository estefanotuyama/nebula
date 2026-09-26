"""Persist exact lesson launch receipts for reused Studies.

Revision ID: 0005
Revises: 0004
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB, UUID

revision: str = "0005"
down_revision: str | Sequence[str] | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "lesson_launch_receipts",
        sa.Column("client_request_id", UUID(as_uuid=True), primary_key=True),
        sa.Column("study_id", UUID(as_uuid=True), nullable=False),
        sa.Column("receipt", JSONB(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["study_id"], ["studies.id"], ondelete="CASCADE"),
    )
    op.create_index("ix_lesson_launch_receipts_study_id", "lesson_launch_receipts", ["study_id"])


def downgrade() -> None:
    op.drop_index("ix_lesson_launch_receipts_study_id", table_name="lesson_launch_receipts")
    op.drop_table("lesson_launch_receipts")
