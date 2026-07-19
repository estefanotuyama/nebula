from datetime import datetime
from uuid import UUID

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.core.models import CreatedAtMixin, UpdatedAtMixin, UUIDPrimaryKeyMixin


class Source(UUIDPrimaryKeyMixin, CreatedAtMixin, UpdatedAtMixin, Base):
    __tablename__ = "sources"
    __table_args__ = (
        CheckConstraint("num_nonnulls(study_id, topic_id) = 1", name="sources_single_owner_check"),
        CheckConstraint("status IN ('uploaded', 'parsing', 'ready', 'failed')", name="sources_status_check"),
        ForeignKeyConstraint(
            ["study_id", "user_id"],
            ["studies.id", "studies.user_id"],
            name="sources_study_id_user_id_fkey",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["topic_id", "user_id"],
            ["topics.id", "topics.user_id"],
            name="sources_topic_id_user_id_fkey",
            ondelete="CASCADE",
        ),
        Index("ix_sources_user_id", "user_id"),
        Index("ix_sources_study_id", "study_id"),
        Index("ix_sources_topic_id", "topic_id"),
    )

    user_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    study_id: Mapped[UUID | None] = mapped_column(PG_UUID(as_uuid=True))
    topic_id: Mapped[UUID | None] = mapped_column(PG_UUID(as_uuid=True))
    filename: Mapped[str] = mapped_column(Text, nullable=False)
    storage_key: Mapped[str] = mapped_column(Text, nullable=False)
    mime: Mapped[str] = mapped_column(Text, nullable=False)
    bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    content_hash: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(Text, nullable=False)
    error_code: Mapped[str | None] = mapped_column(Text)
    page_count: Mapped[int | None] = mapped_column(Integer)
    token_count: Mapped[int | None] = mapped_column(Integer)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class SourcePage(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    __tablename__ = "source_pages"
    __table_args__ = (UniqueConstraint("source_id", "number", name="source_pages_source_id_number_key"),)

    source_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("sources.id", ondelete="CASCADE"), nullable=False
    )
    number: Mapped[int] = mapped_column(Integer, nullable=False)
    title: Mapped[str | None] = mapped_column(Text)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    notes: Mapped[str | None] = mapped_column(Text)
    token_count: Mapped[int] = mapped_column(Integer, nullable=False)


class SourceAsset(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    __tablename__ = "source_assets"
    __table_args__ = (
        UniqueConstraint(
            "source_id",
            "page_number",
            "idx",
            name="source_assets_source_id_page_number_idx_key",
        ),
    )

    source_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("sources.id", ondelete="CASCADE"), nullable=False
    )
    page_number: Mapped[int] = mapped_column(Integer, nullable=False)
    idx: Mapped[int] = mapped_column(Integer, nullable=False)
    path: Mapped[str] = mapped_column(Text, nullable=False)
    mime: Mapped[str] = mapped_column(Text, nullable=False)
