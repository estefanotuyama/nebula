"""Let settled background work start a Tutor turn.

`source_ready` was reserved for the same purpose and never written.

Revision ID: 0006
Revises: 0005
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0006"
down_revision: str | Sequence[str] | None = "0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.drop_constraint("runs_trigger_check", "runs", type_="check")
    op.create_check_constraint(
        "runs_trigger_check",
        "runs",
        "trigger IN ('message', 'interaction', 'lesson_start', 'work_settled')",
    )


def downgrade() -> None:
    op.drop_constraint("runs_trigger_check", "runs", type_="check")
    op.execute("UPDATE runs SET trigger = 'source_ready' WHERE trigger = 'work_settled'")
    op.create_check_constraint(
        "runs_trigger_check",
        "runs",
        "trigger IN ('message', 'interaction', 'lesson_start', 'source_ready')",
    )
