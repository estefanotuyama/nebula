from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.core.models import CreatedAtMixin, UpdatedAtMixin, UUIDPrimaryKeyMixin


class Plan(UUIDPrimaryKeyMixin, CreatedAtMixin, UpdatedAtMixin, Base):
    __tablename__ = "plans"
    __table_args__ = (
        CheckConstraint("status IN ('draft', 'accepted')", name="plans_status_check"),
        CheckConstraint(
            "status <> 'accepted' OR topic_id IS NOT NULL", name="plans_accepted_requires_topic_check"
        ),
        ForeignKeyConstraint(
            ["id", "accepted_version"],
            ["plan_versions.plan_id", "plan_versions.version"],
            name="plans_id_accepted_version_fkey",
            ondelete="RESTRICT",
            use_alter=True,
        ),
        Index("ix_plans_origin_study_id", "origin_study_id"),
        Index("ix_plans_topic_id", "topic_id"),
        Index("ix_plans_canvas_block_id", "canvas_block_id"),
        Index(
            "ix_plans_one_accepted_per_topic",
            "topic_id",
            unique=True,
            postgresql_where=text("status = 'accepted'"),
        ),
    )

    origin_study_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("studies.id", ondelete="SET NULL")
    )
    topic_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("topics.id", ondelete="CASCADE")
    )
    status: Mapped[str] = mapped_column(Text, nullable=False)
    latest_version: Mapped[int] = mapped_column(Integer, nullable=False)
    accepted_version: Mapped[int | None] = mapped_column(Integer)
    canvas_block_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("canvas_blocks.id", ondelete="SET NULL")
    )


class PlanVersion(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    __tablename__ = "plan_versions"
    __table_args__ = (UniqueConstraint("plan_id", "version", name="plan_versions_plan_id_version_key"),)

    plan_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("plans.id", ondelete="CASCADE"), nullable=False
    )
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    snapshot: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)


class PlanItem(UUIDPrimaryKeyMixin, CreatedAtMixin, UpdatedAtMixin, Base):
    __tablename__ = "plan_items"
    __table_args__ = (UniqueConstraint("plan_id", "item_key", name="plan_items_plan_id_item_key_key"),)

    plan_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("plans.id", ondelete="CASCADE"), nullable=False
    )
    item_key: Mapped[str] = mapped_column(Text, nullable=False)
    retired_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class PlanItemCoverage(CreatedAtMixin, UpdatedAtMixin, Base):
    __tablename__ = "plan_item_coverage"
    __table_args__ = (
        CheckConstraint(
            "state IN ('not_started', 'in_progress', 'covered')",
            name="plan_item_coverage_state_check",
        ),
        Index("ix_plan_item_coverage_evidence_study_id", "evidence_study_id"),
    )

    plan_item_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("plan_items.id", ondelete="CASCADE"), primary_key=True
    )
    state: Mapped[str] = mapped_column(Text, nullable=False)
    evidence_summary: Mapped[str | None] = mapped_column(Text)
    evidence_study_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("studies.id", ondelete="SET NULL")
    )


class LessonLaunchReceipt(CreatedAtMixin, Base):
    __tablename__ = "lesson_launch_receipts"
    __table_args__ = (Index("ix_lesson_launch_receipts_study_id", "study_id"),)

    client_request_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True)
    study_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("studies.id", ondelete="CASCADE"), nullable=False
    )
    receipt: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
