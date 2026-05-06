from __future__ import annotations

import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base

if TYPE_CHECKING:
    from app.chat.models import ChatSession
    from app.folders.models import Folder


class Study(Base):
    __tablename__ = "studies"
    __table_args__ = (
        CheckConstraint(
            "status IN ('processing', 'ready', 'failed')",
            name="ck_studies_status",
        ),
        CheckConstraint(
            "source_type IN ('file', 'topic')",
            name="ck_studies_source_type",
        ),
        Index("ix_studies_folder_id", "folder_id"),
        Index("ix_studies_status", "status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        server_default=func.gen_random_uuid(),
    )
    folder_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("folders.id", ondelete="CASCADE"),
        nullable=True,
    )
    title: Mapped[str | None] = mapped_column(Text, nullable=True)
    summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(
        String, nullable=False, server_default="processing"
    )
    language: Mapped[str] = mapped_column(String, nullable=False, server_default="en")
    source_filename: Mapped[str | None] = mapped_column(String, nullable=True)
    source_file_url: Mapped[str | None] = mapped_column(String, nullable=True)
    source_type: Mapped[str] = mapped_column(
        String(16), nullable=False, default="file", server_default="file"
    )
    source_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    source_outline: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    total_slides: Mapped[int | None] = mapped_column(Integer, nullable=True)
    blocks: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    generated_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        server_default=func.now(), onupdate=func.now()
    )

    folder: Mapped[Folder | None] = relationship("Folder", back_populates="studies")
    chat_sessions: Mapped[list[ChatSession]] = relationship(
        "ChatSession",
        back_populates="study",
        passive_deletes=True,
    )
