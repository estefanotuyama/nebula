"""unique_folder_name_per_level

Revision ID: 42ed1c26a23d
Revises: e451b3a37e8f
Create Date: 2026-04-24 14:00:45.057797

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '42ed1c26a23d'
down_revision: Union[str, Sequence[str], None] = 'e451b3a37e8f'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    # Two partial indexes because NULL != NULL in standard SQL:
    # a regular unique index on (name, parent_id) would allow duplicate root folders.
    op.create_index(
        "uq_folders_name_parent",
        "folders",
        ["name", "parent_id"],
        unique=True,
        postgresql_where=sa.text("parent_id IS NOT NULL"),
    )
    op.create_index(
        "uq_folders_name_root",
        "folders",
        ["name"],
        unique=True,
        postgresql_where=sa.text("parent_id IS NULL"),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index("uq_folders_name_root", table_name="folders")
    op.drop_index("uq_folders_name_parent", table_name="folders")
