"""add topic source to studies

Revision ID: 8fd78b5e4d2c
Revises: 42ed1c26a23d
Create Date: 2026-05-01 00:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "8fd78b5e4d2c"
down_revision: str | Sequence[str] | None = "42ed1c26a23d"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.alter_column("studies", "source_filename", existing_type=sa.String(), nullable=True)
    op.alter_column("studies", "source_file_url", existing_type=sa.String(), nullable=True)
    op.add_column(
        "studies",
        sa.Column(
            "source_type",
            sa.String(length=16),
            server_default="file",
            nullable=False,
        ),
    )
    op.create_check_constraint(
        "ck_studies_source_type",
        "studies",
        "source_type IN ('file', 'topic')",
    )
    op.add_column("studies", sa.Column("source_text", sa.Text(), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("studies", "source_text")
    op.drop_constraint("ck_studies_source_type", "studies", type_="check")
    op.drop_column("studies", "source_type")
    op.execute("UPDATE studies SET source_filename = '' WHERE source_filename IS NULL")
    op.execute("UPDATE studies SET source_file_url = '' WHERE source_file_url IS NULL")
    op.alter_column(
        "studies", "source_file_url", existing_type=sa.String(), nullable=False
    )
    op.alter_column(
        "studies", "source_filename", existing_type=sa.String(), nullable=False
    )
