"""Initial schema with pgvector extension, users, complaints, status_history, and audit_log.

Revision ID: 0001_initial_schema
Revises:
Create Date: 2026-12-04 23:20:00
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from pgvector.sqlalchemy import Vector
from sqlalchemy.dialects import postgresql

revision: str = "0001_initial_schema"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


complaint_category_enum = postgresql.ENUM(
    "Late Delivery",
    "Product Bug",
    "Manufacturing Issue",
    "Invoice Issue",
    "Assembling Issue",
    name="complaint_category",
    create_type=False,
)

complaint_priority_enum = postgresql.ENUM(
    "Low",
    "Medium",
    "High",
    name="complaint_priority",
    create_type=False,
)

complaint_sentiment_enum = postgresql.ENUM(
    "Angry",
    "Frustrated",
    "Neutral",
    "Satisfied",
    name="complaint_sentiment",
    create_type=False,
)

complaint_status_enum = postgresql.ENUM(
    "pending",
    "in_progress",
    "resolved",
    name="complaint_status",
    create_type=False,
)

processing_state_enum = postgresql.ENUM(
    "uploaded",
    "transcribing",
    "analyzing",
    "done",
    "failed",
    name="processing_state",
    create_type=False,
)


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")

    bind = op.get_bind()
    complaint_category_enum.create(bind, checkfirst=True)
    complaint_priority_enum.create(bind, checkfirst=True)
    complaint_sentiment_enum.create(bind, checkfirst=True)
    complaint_status_enum.create(bind, checkfirst=True)
    processing_state_enum.create(bind, checkfirst=True)

    op.create_table(
        "users",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("email", sa.String(length=255), nullable=False),
        sa.Column("password_hash", sa.Text(), nullable=False),
        sa.Column("full_name", sa.String(length=120), nullable=False),
        sa.Column("role", sa.String(length=32), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_users")),
    )
    op.create_index(op.f("ix_users_email"), "users", ["email"], unique=True)

    op.create_table(
        "complaints",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("audio_path", sa.Text(), nullable=False),
        sa.Column("original_filename", sa.String(length=255), nullable=False),
        sa.Column("mime_type", sa.String(length=100), nullable=False),
        sa.Column("transcript", sa.Text(), nullable=True),
        sa.Column("transcript_en", sa.Text(), nullable=True),
        sa.Column("transcript_segments", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("language", sa.String(length=32), nullable=True),
        sa.Column("customer_name", sa.Text(), nullable=True),
        sa.Column("customer_phone", sa.Text(), nullable=True),
        sa.Column("product", sa.String(length=120), nullable=True),
        sa.Column("category", complaint_category_enum, nullable=True),
        sa.Column("summary", sa.Text(), nullable=True),
        sa.Column("priority", complaint_priority_enum, nullable=True),
        sa.Column("priority_reason", sa.Text(), nullable=True),
        sa.Column("sentiment", complaint_sentiment_enum, nullable=True),
        sa.Column("confidence", sa.Float(), nullable=True),
        sa.Column("needs_review", sa.Boolean(), nullable=False),
        sa.Column("ai_original", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("admin_corrected", sa.Boolean(), nullable=False),
        sa.Column("suggested_reply", sa.Text(), nullable=True),
        sa.Column("key_issues", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("status", complaint_status_enum, nullable=False),
        sa.Column("processing_state", processing_state_enum, nullable=False),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("prompt_version", sa.String(length=32), nullable=True),
        sa.Column("stt_model", sa.String(length=64), nullable=True),
        sa.Column("llm_model", sa.String(length=128), nullable=True),
        sa.Column("sla_due_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("embedding", Vector(384), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_complaints")),
    )
    op.create_index("ix_complaints_product", "complaints", ["product"], unique=False)
    op.create_index("ix_complaints_category", "complaints", ["category"], unique=False)
    op.create_index("ix_complaints_priority", "complaints", ["priority"], unique=False)
    op.create_index("ix_complaints_status", "complaints", ["status"], unique=False)
    op.create_index("ix_complaints_created_at", "complaints", ["created_at"], unique=False)
    op.create_index(
        "ix_complaints_embedding_hnsw",
        "complaints",
        ["embedding"],
        unique=False,
        postgresql_using="hnsw",
        postgresql_ops={"embedding": "vector_cosine_ops"},
    )

    op.create_table(
        "status_history",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("complaint_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("from_status", complaint_status_enum, nullable=True),
        sa.Column("to_status", complaint_status_enum, nullable=False),
        sa.Column("changed_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column(
            "changed_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["changed_by"],
            ["users.id"],
            name=op.f("fk_status_history_changed_by_users"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["complaint_id"],
            ["complaints.id"],
            name=op.f("fk_status_history_complaint_id_complaints"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_status_history")),
    )
    op.create_index(
        "ix_status_history_complaint_id",
        "status_history",
        ["complaint_id"],
        unique=False,
    )

    op.create_table(
        "audit_log",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("complaint_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("actor_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("action", sa.String(length=64), nullable=False),
        sa.Column("changes", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["actor_id"],
            ["users.id"],
            name=op.f("fk_audit_log_actor_id_users"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["complaint_id"],
            ["complaints.id"],
            name=op.f("fk_audit_log_complaint_id_complaints"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_audit_log")),
    )
    op.create_index("ix_audit_log_complaint_id", "audit_log", ["complaint_id"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_audit_log_complaint_id", table_name="audit_log")
    op.drop_table("audit_log")

    op.drop_index("ix_status_history_complaint_id", table_name="status_history")
    op.drop_table("status_history")

    op.drop_index(
        "ix_complaints_embedding_hnsw",
        table_name="complaints",
        postgresql_using="hnsw",
        postgresql_ops={"embedding": "vector_cosine_ops"},
    )
    op.drop_index("ix_complaints_created_at", table_name="complaints")
    op.drop_index("ix_complaints_status", table_name="complaints")
    op.drop_index("ix_complaints_priority", table_name="complaints")
    op.drop_index("ix_complaints_category", table_name="complaints")
    op.drop_index("ix_complaints_product", table_name="complaints")
    op.drop_table("complaints")

    op.drop_index(op.f("ix_users_email"), table_name="users")
    op.drop_table("users")

    bind = op.get_bind()
    processing_state_enum.drop(bind, checkfirst=True)
    complaint_status_enum.drop(bind, checkfirst=True)
    complaint_sentiment_enum.drop(bind, checkfirst=True)
    complaint_priority_enum.drop(bind, checkfirst=True)
    complaint_category_enum.drop(bind, checkfirst=True)
