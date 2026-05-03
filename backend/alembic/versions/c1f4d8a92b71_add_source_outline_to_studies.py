"""add source_outline to studies

Revision ID: c1f4d8a92b71
Revises: 8fd78b5e4d2c
Create Date: 2026-05-03 00:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "c1f4d8a92b71"
down_revision: str | Sequence[str] | None = "8fd78b5e4d2c"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "studies",
        sa.Column("source_outline", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("studies", "source_outline")
