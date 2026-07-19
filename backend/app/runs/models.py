from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Identity,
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


class Run(UUIDPrimaryKeyMixin, CreatedAtMixin, UpdatedAtMixin, Base):
    __tablename__ = "runs"
    __table_args__ = (
        CheckConstraint(
            "trigger IN ('message', 'interaction', 'lesson_start', 'source_ready')",
            name="runs_trigger_check",
        ),
        CheckConstraint(
            "status IN ('queued', 'running', 'cancel_requested', 'completed', 'failed', 'cancelled')",
            name="runs_status_check",
        ),
        UniqueConstraint("study_id", "run_seq", name="runs_study_id_run_seq_key"),
        Index(
            "ix_runs_one_running_per_study",
            "study_id",
            unique=True,
            postgresql_where=text("status = 'running'"),
        ),
        Index("ix_runs_study_id_run_seq_desc", "study_id", text("run_seq DESC")),
    )

    study_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("studies.id", ondelete="CASCADE"), nullable=False
    )
    run_seq: Mapped[int] = mapped_column(Integer, nullable=False)
    trigger: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(Text, nullable=False)
    client_message_id: Mapped[UUID | None] = mapped_column(PG_UUID(as_uuid=True))
    model_messages: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, nullable=False)
    schema_version: Mapped[int] = mapped_column(Integer, nullable=False)
    usage: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    error_code: Mapped[str | None] = mapped_column(Text)
    error_detail: Mapped[str | None] = mapped_column(Text)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class RunEvent(CreatedAtMixin, Base):
    __tablename__ = "run_events"
    __table_args__ = (
        UniqueConstraint("study_id", "event_seq", name="run_events_study_id_event_seq_key"),
        Index("ix_run_events_run_id", "run_id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    study_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("studies.id", ondelete="CASCADE"), nullable=False
    )
    event_seq: Mapped[int] = mapped_column(Integer, nullable=False)
    run_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("runs.id", ondelete="SET NULL")
    )
    kind: Mapped[str] = mapped_column(Text, nullable=False)
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)


class InteractionEvent(CreatedAtMixin, UpdatedAtMixin, Base):
    __tablename__ = "interaction_events"
    __table_args__ = (
        CheckConstraint("delivery IN ('queued', 'immediate')", name="interaction_events_delivery_check"),
        Index("ix_interaction_events_study_id", "study_id"),
        Index("ix_interaction_events_block_id", "block_id"),
        Index("ix_interaction_events_claimed_by_run_id", "claimed_by_run_id"),
        Index(
            "ix_interaction_events_closed_attempt_per_block_revision",
            "block_id",
            "block_revision",
            unique=True,
            postgresql_where=text("kind IN ('quiz_answer', 'predict_reveal_flip')"),
        ),
        Index(
            "ix_interaction_events_pending_by_study",
            "study_id",
            postgresql_where=text("consumed_at IS NULL"),
        ),
    )

    event_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True)
    study_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("studies.id", ondelete="CASCADE"), nullable=False
    )
    block_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("canvas_blocks.id", ondelete="CASCADE"), nullable=False
    )
    block_revision: Mapped[int] = mapped_column(Integer, nullable=False)
    kind: Mapped[str] = mapped_column(Text, nullable=False)
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    delivery: Mapped[str] = mapped_column(Text, nullable=False)
    claimed_by_run_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("runs.id", ondelete="SET NULL")
    )
    claimed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    consumed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
