"""Complaint repository encapsulating all SQLAlchemy queries for complaints and history."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import asc, case, desc, func, or_, select
from sqlalchemy.orm import Session
from sqlalchemy.sql import ColumnElement

from app.models.audit_log import AuditLog
from app.models.complaint import Complaint
from app.models.enums import (
    ComplaintCategory,
    ComplaintPriority,
    ComplaintSentiment,
    ComplaintStatus,
    ProcessingState,
)
from app.models.status_history import StatusHistory
from app.schemas.complaint import ComplaintSortField


class ComplaintRepository:
    """Data access layer for Complaint, StatusHistory, and AuditLog records."""

    def __init__(self, db: Session) -> None:
        self._db = db

    def create_uploaded(
        self,
        *,
        complaint_id: uuid.UUID,
        audio_path: str,
        original_filename: str,
        mime_type: str,
        customer_name: str | None,
        customer_phone: str | None,
    ) -> Complaint:
        """Create a complaint in `uploaded` state along with its initial status history."""
        complaint = Complaint(
            id=complaint_id,
            audio_path=audio_path,
            original_filename=original_filename,
            mime_type=mime_type,
            customer_name=customer_name,
            customer_phone=customer_phone,
            status=ComplaintStatus.PENDING,
            processing_state=ProcessingState.UPLOADED,
        )
        history = StatusHistory(
            complaint_id=complaint_id,
            from_status=None,
            to_status=ComplaintStatus.PENDING,
            changed_by=None,
        )
        self._db.add(complaint)
        self._db.add(history)
        self._db.commit()
        self._db.refresh(complaint)
        return complaint

    def get_by_id(self, complaint_id: uuid.UUID) -> Complaint | None:
        """Retrieve a complaint by primary key UUID."""
        stmt = select(Complaint).where(Complaint.id == complaint_id)
        return self._db.scalar(stmt)

    def _build_filters(
        self,
        *,
        priority: ComplaintPriority | None = None,
        category: ComplaintCategory | None = None,
        product: str | None = None,
        status: ComplaintStatus | None = None,
        date_from: datetime | None = None,
        date_to: datetime | None = None,
        q: str | None = None,
    ) -> list[ColumnElement[bool]]:
        clauses: list[ColumnElement[bool]] = []
        if priority is not None:
            clauses.append(Complaint.priority == priority)
        if category is not None:
            clauses.append(Complaint.category == category)
        if product is not None and product.strip():
            clauses.append(Complaint.product == product.strip())
        if status is not None:
            clauses.append(Complaint.status == status)
        if date_from is not None:
            clauses.append(Complaint.created_at >= date_from)
        if date_to is not None:
            clauses.append(Complaint.created_at <= date_to)
        if q is not None and q.strip():
            pattern = f"%{q.strip()}%"
            clauses.append(
                or_(
                    Complaint.summary.ilike(pattern),
                    Complaint.product.ilike(pattern),
                    Complaint.priority_reason.ilike(pattern),
                    Complaint.original_filename.ilike(pattern),
                )
            )
        return clauses

    def _order_by_clause(self, sort: ComplaintSortField) -> list[Any]:
        priority_rank = case(
            (Complaint.priority == ComplaintPriority.HIGH, 3),
            (Complaint.priority == ComplaintPriority.MEDIUM, 2),
            (Complaint.priority == ComplaintPriority.LOW, 1),
            else_=0,
        )
        if sort == ComplaintSortField.CREATED_AT_ASC:
            return [asc(Complaint.created_at)]
        if sort == ComplaintSortField.PRIORITY_DESC:
            return [desc(priority_rank), desc(Complaint.created_at)]
        if sort == ComplaintSortField.PRIORITY_ASC:
            return [asc(priority_rank), desc(Complaint.created_at)]
        if sort == ComplaintSortField.SLA_DUE_AT_ASC:
            return [asc(Complaint.sla_due_at).nulls_last(), desc(Complaint.created_at)]
        return [desc(Complaint.created_at)]

    def list_complaints(
        self,
        *,
        priority: ComplaintPriority | None = None,
        category: ComplaintCategory | None = None,
        product: str | None = None,
        status: ComplaintStatus | None = None,
        date_from: datetime | None = None,
        date_to: datetime | None = None,
        q: str | None = None,
        sort: ComplaintSortField = ComplaintSortField.CREATED_AT_DESC,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[Complaint], int]:
        """Return paginated complaints matching filters along with total matching count."""
        filters = self._build_filters(
            priority=priority,
            category=category,
            product=product,
            status=status,
            date_from=date_from,
            date_to=date_to,
            q=q,
        )

        count_stmt = select(func.count(Complaint.id)).where(*filters)
        total = int(self._db.scalar(count_stmt) or 0)

        stmt = (
            select(Complaint)
            .where(*filters)
            .order_by(*self._order_by_clause(sort))
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        items = list(self._db.scalars(stmt).all())
        return items, total

    def list_filtered_all(
        self,
        *,
        priority: ComplaintPriority | None = None,
        category: ComplaintCategory | None = None,
        product: str | None = None,
        status: ComplaintStatus | None = None,
        date_from: datetime | None = None,
        date_to: datetime | None = None,
        q: str | None = None,
    ) -> list[Complaint]:
        """Return all matching complaints ordered newest first for grouping and CSV export."""
        filters = self._build_filters(
            priority=priority,
            category=category,
            product=product,
            status=status,
            date_from=date_from,
            date_to=date_to,
            q=q,
        )
        stmt = select(Complaint).where(*filters).order_by(desc(Complaint.created_at))
        return list(self._db.scalars(stmt).all())

    def update_processing_state(
        self,
        complaint: Complaint,
        state: ProcessingState,
        error_message: str | None = None,
    ) -> Complaint:
        """Persist a pipeline processing_state transition and optional safe error message."""
        complaint.processing_state = state
        complaint.error_message = error_message
        self._db.add(complaint)
        self._db.commit()
        self._db.refresh(complaint)
        return complaint

    def save_transcription(
        self,
        complaint: Complaint,
        *,
        transcript: str,
        transcript_en: str,
        segments: list[dict[str, Any]],
        language: str,
        stt_model: str,
        next_state: ProcessingState,
    ) -> Complaint:
        """Persist encrypted transcripts, timestamped segments, language, and next state."""
        complaint.transcript = transcript
        complaint.transcript_en = transcript_en
        complaint.transcript_segments = segments
        complaint.language = language
        complaint.stt_model = stt_model
        complaint.processing_state = next_state
        complaint.error_message = None
        self._db.add(complaint)
        self._db.commit()
        self._db.refresh(complaint)
        return complaint

    def save_analysis(
        self,
        complaint: Complaint,
        *,
        product: str,
        category: ComplaintCategory,
        summary: str,
        priority: ComplaintPriority,
        priority_reason: str,
        sentiment: ComplaintSentiment,
        confidence: float,
        needs_review: bool,
        ai_original: dict[str, Any],
        suggested_reply: str,
        key_issues: list[str],
        prompt_version: str,
        llm_model: str,
        sla_due_at: datetime,
        embedding: list[float] | None = None,
        next_state: ProcessingState = ProcessingState.DONE,
    ) -> Complaint:
        """Persist structured LLM analysis, embedding, SLA due date, and mark done."""
        complaint.product = product
        complaint.category = category
        complaint.summary = summary
        complaint.priority = priority
        complaint.priority_reason = priority_reason
        complaint.sentiment = sentiment
        complaint.confidence = confidence
        complaint.needs_review = needs_review
        complaint.ai_original = ai_original
        complaint.admin_corrected = False
        complaint.suggested_reply = suggested_reply
        complaint.key_issues = key_issues
        complaint.prompt_version = prompt_version
        complaint.llm_model = llm_model
        complaint.sla_due_at = sla_due_at
        if embedding is not None:
            complaint.embedding = embedding
        complaint.processing_state = next_state
        complaint.error_message = None
        self._db.add(complaint)
        self._db.commit()
        self._db.refresh(complaint)
        return complaint

    def find_similar(
        self,
        complaint: Complaint,
        *,
        threshold: float,
        window_days: int,
        limit: int = 5,
    ) -> list[tuple[Complaint, float]]:
        """Query pgvector cosine similarity within the configured time window."""
        if complaint.embedding is None:
            return []

        distance_expr = Complaint.embedding.cosine_distance(complaint.embedding)
        similarity_expr = (1.0 - distance_expr).label("similarity")
        window_start = complaint.created_at - timedelta(days=window_days)
        window_end = complaint.created_at + timedelta(days=window_days)

        stmt = (
            select(Complaint, similarity_expr)
            .where(
                Complaint.id != complaint.id,
                Complaint.embedding.is_not(None),
                Complaint.created_at >= window_start,
                Complaint.created_at <= window_end,
                (1.0 - distance_expr) >= threshold,
            )
            .order_by(distance_expr.asc())
            .limit(limit)
        )
        rows = self._db.execute(stmt).all()
        return [(row[0], float(row[1])) for row in rows]

    def update_status(
        self,
        complaint: Complaint,
        *,
        new_status: ComplaintStatus,
        changed_by: uuid.UUID,
    ) -> Complaint:
        """Update operational status, resolved_at timestamp, and append status_history."""
        old_status = complaint.status
        if old_status == new_status:
            return complaint

        complaint.status = new_status
        complaint.resolved_at = (
            datetime.now(UTC) if new_status == ComplaintStatus.RESOLVED else None
        )

        history = StatusHistory(
            complaint_id=complaint.id,
            from_status=old_status,
            to_status=new_status,
            changed_by=changed_by,
        )
        self._db.add(complaint)
        self._db.add(history)
        self._db.commit()
        self._db.refresh(complaint)
        return complaint

    def apply_admin_correction(
        self,
        complaint: Complaint,
        *,
        updates: dict[str, Any],
        changes: dict[str, dict[str, Any]],
        actor_id: uuid.UUID,
    ) -> Complaint:
        """Apply admin analysis corrections while preserving ai_original and recording audit_log."""
        for field, value in updates.items():
            setattr(complaint, field, value)
        complaint.admin_corrected = True

        audit = AuditLog(
            complaint_id=complaint.id,
            actor_id=actor_id,
            action="analysis_corrected",
            changes=changes,
        )
        self._db.add(complaint)
        self._db.add(audit)
        self._db.commit()
        self._db.refresh(complaint)
        return complaint

    def get_history(
        self,
        complaint_id: uuid.UUID,
    ) -> tuple[list[StatusHistory], list[AuditLog]]:
        """Retrieve chronological status history and admin correction audit log."""
        status_stmt = (
            select(StatusHistory)
            .where(StatusHistory.complaint_id == complaint_id)
            .order_by(asc(StatusHistory.changed_at))
        )
        audit_stmt = (
            select(AuditLog)
            .where(AuditLog.complaint_id == complaint_id)
            .order_by(asc(AuditLog.created_at))
        )
        return (
            list(self._db.scalars(status_stmt).all()),
            list(self._db.scalars(audit_stmt).all()),
        )

    def reset_for_retry(self, complaint: Complaint) -> Complaint:
        """Reset a failed complaint back to `uploaded` and clear previous error_message."""
        complaint.processing_state = ProcessingState.UPLOADED
        complaint.error_message = None
        self._db.add(complaint)
        self._db.commit()
        self._db.refresh(complaint)
        return complaint
