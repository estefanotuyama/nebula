from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, ForeignKeyConstraint, Index, Text, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.core.models import CreatedAtMixin, UpdatedAtMixin, UUIDPrimaryKeyMixin


class LearnerNote(UUIDPrimaryKeyMixin, CreatedAtMixin, UpdatedAtMixin, Base):
    __tablename__ = "learner_notes"
    __table_args__ = (
        CheckConstraint("scope IN ('user', 'topic')", name="learner_notes_scope_check"),
        CheckConstraint(
            "kind IN ('struggle', 'misconception', 'clicked', 'prior_knowledge', 'goal_constraint', "
            "'preference')",
            name="learner_notes_kind_check",
        ),
        CheckConstraint("basis IN ('stated', 'inferred')", name="learner_notes_basis_check"),
        CheckConstraint("status IN ('active', 'resolved', 'superseded')", name="learner_notes_status_check"),
        CheckConstraint("(scope = 'user') = (topic_id IS NULL)", name="learner_notes_scope_topic_id_check"),
        ForeignKeyConstraint(
            ["topic_id", "user_id"],
            ["topics.id", "topics.user_id"],
            name="learner_notes_topic_id_user_id_fkey",
            ondelete="CASCADE",
        ),
        Index("ix_learner_notes_user_id", "user_id"),
        Index(
            "ix_learner_notes_user_scope_active",
            "user_id",
            postgresql_where=text("scope = 'user' AND status = 'active'"),
        ),
        Index("ix_learner_notes_topic_id_status", "topic_id", "status"),
        Index(
            "ix_learner_notes_user_scope_concept_kind",
            "user_id",
            "concept_key",
            "kind",
            unique=True,
            postgresql_where=text("scope = 'user'"),
        ),
        Index(
            "ix_learner_notes_topic_scope_concept_kind",
            "topic_id",
            "concept_key",
            "kind",
            unique=True,
            postgresql_where=text("scope = 'topic'"),
        ),
    )

    user_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    scope: Mapped[str] = mapped_column(Text, nullable=False)
    topic_id: Mapped[UUID | None] = mapped_column(PG_UUID(as_uuid=True))
    concept_key: Mapped[str] = mapped_column(Text, nullable=False)
    kind: Mapped[str] = mapped_column(Text, nullable=False)
    observation: Mapped[str] = mapped_column(Text, nullable=False)
    basis: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(Text, nullable=False)
    evidence_refs: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, nullable=False)
    last_observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
