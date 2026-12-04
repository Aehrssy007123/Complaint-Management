"""Complaint ORM model storing encrypted PII/transcripts and structured AI fields."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from pgvector.sqlalchemy import Vector
from sqlalchemy import Boolean, DateTime, Enum, Float, Index, String, Text, func
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.db.types import EncryptedText
from app.models.enums import (
    ComplaintCategory,
    ComplaintPriority,
    ComplaintSentiment,
    ComplaintStatus,
    ProcessingState,
)


def _enum_values(enum_cls: type[Any]) -> list[str]:
    return [str(member.value) for member in enum_cls]


class Complaint(Base):
    """Voice complaint record with encrypted sensitive fields and pgvector embedding."""

    __tablename__ = "complaints"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    audio_path: Mapped[str] = mapped_column(Text, nullable=False)
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    mime_type: Mapped[str] = mapped_column(String(100), nullable=False)

    transcript: Mapped[str | None] = mapped_column(EncryptedText(), nullable=True)
    transcript_en: Mapped[str | None] = mapped_column(EncryptedText(), nullable=True)
    transcript_segments: Mapped[list[dict[str, Any]] | None] = mapped_column(JSONB, nullable=True)
    language: Mapped[str | None] = mapped_column(String(32), nullable=True)

    customer_name: Mapped[str | None] = mapped_column(EncryptedText(), nullable=True)
    customer_phone: Mapped[str | None] = mapped_column(EncryptedText(), nullable=True)

    product: Mapped[str | None] = mapped_column(String(120), nullable=True)
    category: Mapped[ComplaintCategory | None] = mapped_column(
        Enum(
            ComplaintCategory,
            name="complaint_category",
            values_callable=_enum_values,
        ),
        nullable=True,
    )
    summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    priority: Mapped[ComplaintPriority | None] = mapped_column(
        Enum(
            ComplaintPriority,
            name="complaint_priority",
            values_callable=_enum_values,
        ),
        nullable=True,
    )
    priority_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    sentiment: Mapped[ComplaintSentiment | None] = mapped_column(
        Enum(
            ComplaintSentiment,
            name="complaint_sentiment",
            values_callable=_enum_values,
        ),
        nullable=True,
    )
    confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    needs_review: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    ai_original: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    admin_corrected: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    suggested_reply: Mapped[str | None] = mapped_column(Text, nullable=True)
    key_issues: Mapped[list[str] | None] = mapped_column(JSONB, nullable=True)

    status: Mapped[ComplaintStatus] = mapped_column(
        Enum(
            ComplaintStatus,
            name="complaint_status",
            values_callable=_enum_values,
        ),
        default=ComplaintStatus.PENDING,
        nullable=False,
    )
    processing_state: Mapped[ProcessingState] = mapped_column(
        Enum(
            ProcessingState,
            name="processing_state",
            values_callable=_enum_values,
        ),
        default=ProcessingState.UPLOADED,
        nullable=False,
    )
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    prompt_version: Mapped[str | None] = mapped_column(String(32), nullable=True)
    stt_model: Mapped[str | None] = mapped_column(String(64), nullable=True)
    llm_model: Mapped[str | None] = mapped_column(String(128), nullable=True)

    sla_due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    embedding: Mapped[list[float] | None] = mapped_column(Vector(384), nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    __table_args__ = (
        Index("ix_complaints_product", "product"),
        Index("ix_complaints_category", "category"),
        Index("ix_complaints_priority", "priority"),
        Index("ix_complaints_status", "status"),
        Index("ix_complaints_created_at", "created_at"),
        Index(
            "ix_complaints_embedding_hnsw",
            "embedding",
            postgresql_using="hnsw",
            postgresql_ops={"embedding": "vector_cosine_ops"},
        ),
    )
