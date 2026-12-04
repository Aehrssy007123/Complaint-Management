"""Unit tests verifying ORM table metadata, indexes, and column encryption wiring."""

from __future__ import annotations

import app.models  # noqa: F401
from app.db.base import Base
from app.db.types import EncryptedText
from app.models.complaint import Complaint


def test_all_required_tables_and_indexes_registered() -> None:
    """All four domain tables and required complaint indexes exist in SQLAlchemy metadata."""
    table_names = set(Base.metadata.tables.keys())
    assert table_names == {"users", "complaints", "status_history", "audit_log"}

    complaint_indexes = {idx.name for idx in Complaint.__table__.indexes}
    assert {
        "ix_complaints_product",
        "ix_complaints_category",
        "ix_complaints_priority",
        "ix_complaints_status",
        "ix_complaints_created_at",
        "ix_complaints_embedding_hnsw",
    }.issubset(complaint_indexes)


def test_sensitive_complaint_columns_use_encrypted_text() -> None:
    """PII and transcript columns use EncryptedText while filter columns remain plain."""
    cols = Complaint.__table__.columns
    for encrypted_col in ("transcript", "transcript_en", "customer_name", "customer_phone"):
        assert isinstance(cols[encrypted_col].type, EncryptedText)

    for plain_col in ("product", "category", "priority", "status", "created_at"):
        assert not isinstance(cols[plain_col].type, EncryptedText)
