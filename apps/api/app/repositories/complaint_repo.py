"""Complaint repository encapsulating all SQLAlchemy queries for complaints and history."""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.complaint import Complaint
from app.models.enums import ComplaintStatus, ProcessingState
from app.models.status_history import StatusHistory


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

    def reset_for_retry(self, complaint: Complaint) -> Complaint:
        """Reset a failed complaint back to `uploaded` and clear previous error_message."""
        complaint.processing_state = ProcessingState.UPLOADED
        complaint.error_message = None
        self._db.add(complaint)
        self._db.commit()
        self._db.refresh(complaint)
        return complaint
