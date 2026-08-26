"""library lists topic assigned studies

Revision ID: 0003
Revises: 0002
Create Date: 2026-08-26 08:15:21.567787
"""

from collections.abc import Sequence

import sqlalchemy as sa


from alembic import op

revision: str = "0003"
down_revision: str | Sequence[str] | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # The library lists every study the learner owns, so its index can no longer be partial on
    # topic_id IS NULL -- that predicate is what made an adopted study disappear from the rail.
    op.drop_index(
        op.f("ix_studies_user_id_last_activity_at_standalone"),
        table_name="studies",
        postgresql_where="((topic_id IS NULL) AND (deleted_at IS NULL))",
    )
    op.create_index(
        "ix_studies_user_id_last_activity_at",
        "studies",
        ["user_id", sa.literal_column("last_activity_at DESC")],
        unique=False,
        postgresql_where=sa.text("deleted_at IS NULL"),
    )


def downgrade() -> None:
    # The library lists every study the learner owns, so its index can no longer be partial on
    # topic_id IS NULL -- that predicate is what made an adopted study disappear from the rail.
    op.drop_index(
        "ix_studies_user_id_last_activity_at",
        table_name="studies",
        postgresql_where=sa.text("deleted_at IS NULL"),
    )
    op.create_index(
        op.f("ix_studies_user_id_last_activity_at_standalone"),
        "studies",
        ["user_id", sa.literal_column("last_activity_at DESC")],
        unique=False,
        postgresql_where="((topic_id IS NULL) AND (deleted_at IS NULL))",
    )
