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
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.core.models import CreatedAtMixin, UpdatedAtMixin, UUIDPrimaryKeyMixin

# A study is born nameless and takes the name of the first heading it teaches. Only a study still
# carrying this placeholder may be retitled, so a study names itself once and then keeps that name.
UNTITLED_STUDY_TITLE = "Untitled study"

# A study is likewise born with no language recorded. Only the Tutor can write language to user
# memory. This is what the column carries until it does, and
# the same word an unresolved audience frame carries -- so it must stay a word the sub-agent prompts
# have a rule for, never a locale code no standard defines.
UNDETERMINED_LANGUAGE = "undetermined"


class Study(UUIDPrimaryKeyMixin, CreatedAtMixin, UpdatedAtMixin, Base):
    __tablename__ = "studies"
    __table_args__ = (
        UniqueConstraint("id", "user_id", name="studies_id_user_id_key"),
        ForeignKeyConstraint(
            ["topic_id", "user_id"],
            ["topics.id", "topics.user_id"],
            name="studies_topic_id_user_id_fkey",
            ondelete="SET NULL (topic_id)",
        ),
        Index("ix_studies_user_id", "user_id"),
        Index("ix_studies_topic_id", "topic_id"),
        Index("ix_studies_plan_item_id", "plan_item_id"),
        Index(
            "ix_studies_client_request_id",
            "client_request_id",
            unique=True,
            postgresql_where=text("client_request_id IS NOT NULL"),
        ),
        Index(
            "ix_studies_user_id_last_activity_at",
            "user_id",
            text("last_activity_at DESC"),
            postgresql_where=text("deleted_at IS NULL"),
        ),
        Index(
            "ix_studies_topic_id_last_activity_at",
            "topic_id",
            text("last_activity_at DESC"),
            postgresql_where=text("deleted_at IS NULL"),
        ),
    )

    user_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    topic_id: Mapped[UUID | None] = mapped_column(PG_UUID(as_uuid=True))
    plan_item_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey(
            "plan_items.id",
            name="studies_plan_item_id_fkey",
            ondelete="SET NULL",
            use_alter=True,
        ),
    )
    client_request_id: Mapped[UUID | None] = mapped_column(PG_UUID(as_uuid=True))
    title: Mapped[str] = mapped_column(Text, nullable=False)
    language: Mapped[str] = mapped_column(Text, nullable=False)
    canvas_version: Mapped[int] = mapped_column(Integer, nullable=False)
    thread_summary: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    summary_through_run_seq: Mapped[int | None] = mapped_column(Integer)
    last_activity_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class StudyMessage(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    __tablename__ = "study_messages"
    __table_args__ = (
        CheckConstraint("role IN ('user', 'assistant')", name="study_messages_role_check"),
        UniqueConstraint("study_id", "seq", name="study_messages_study_id_seq_key"),
        Index("ix_study_messages_run_id", "run_id"),
        Index("ix_study_messages_pinned_block_id", "pinned_block_id"),
    )

    study_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("studies.id", ondelete="CASCADE"), nullable=False
    )
    seq: Mapped[int] = mapped_column(Integer, nullable=False)
    run_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("runs.id", ondelete="SET NULL")
    )
    role: Mapped[str] = mapped_column(Text, nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    pinned_block_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("canvas_blocks.id", ondelete="SET NULL")
    )
    source_ids: Mapped[list[UUID]] = mapped_column(
        ARRAY(PG_UUID(as_uuid=True)), nullable=False, default=list, server_default=text("'{}'::uuid[]")
    )
