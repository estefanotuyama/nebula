from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, Integer, Text, UniqueConstraint, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.core.models import CreatedAtMixin, UpdatedAtMixin, UUIDPrimaryKeyMixin


class CanvasBlock(UUIDPrimaryKeyMixin, CreatedAtMixin, UpdatedAtMixin, Base):
    __tablename__ = "canvas_blocks"
    __table_args__ = (
        CheckConstraint(
            "type IN ('heading', 'text', 'callout', 'key_points', 'table', 'comparison', "
            "'timeline', 'chart', 'formula', 'code', 'image', 'flow', 'illustration', "
            "'quiz', 'predict_reveal', 'worked_example', 'misconception', 'analogy', 'plan')",
            name="canvas_blocks_type_check",
        ),
        CheckConstraint(
            "status IN ('active', 'pending', 'degraded', 'failed')",
            name="canvas_blocks_status_check",
        ),
        UniqueConstraint(
            "study_id",
            "position",
            name="canvas_blocks_study_id_position_key",
            deferrable=True,
            initially="DEFERRED",
        ),
        Index("ix_canvas_blocks_created_by_run_id", "created_by_run_id"),
    )

    study_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("studies.id", ondelete="CASCADE"), nullable=False
    )
    position: Mapped[int] = mapped_column(Integer, nullable=False)
    type: Mapped[str] = mapped_column(Text, nullable=False)
    revision: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(Text, nullable=False)
    semantic_label: Mapped[str] = mapped_column(Text, nullable=False)
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    source_refs: Mapped[list[dict[str, Any]] | None] = mapped_column(JSONB)
    degraded_from: Mapped[str | None] = mapped_column(Text)
    created_by_run_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("runs.id", ondelete="SET NULL")
    )


class PatchReceipt(CreatedAtMixin, Base):
    __tablename__ = "patch_receipts"
    __table_args__ = (Index("ix_patch_receipts_study_id", "study_id"),)

    command_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True)
    study_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("studies.id", ondelete="CASCADE"), nullable=False
    )
    receipt: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)


class IllustrationJob(UUIDPrimaryKeyMixin, CreatedAtMixin, UpdatedAtMixin, Base):
    __tablename__ = "illustration_jobs"
    __table_args__ = (
        CheckConstraint(
            "status IN ('queued', 'running', 'succeeded', 'failed', 'interrupted')",
            name="illustration_jobs_status_check",
        ),
        Index("ix_illustration_jobs_study_id", "study_id"),
        Index("ix_illustration_jobs_block_id", "block_id"),
        Index(
            "ix_illustration_jobs_active_by_study",
            "study_id",
            postgresql_where=text("status IN ('queued', 'running')"),
        ),
    )

    study_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("studies.id", ondelete="CASCADE"), nullable=False
    )
    block_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("canvas_blocks.id", ondelete="CASCADE"), nullable=False
    )
    expected_block_revision: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(Text, nullable=False)
    request: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    attempts: Mapped[int] = mapped_column(Integer, nullable=False)
    error_code: Mapped[str | None] = mapped_column(Text)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
