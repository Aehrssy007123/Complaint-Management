"""Complaint intake and retry orchestration service."""

from __future__ import annotations

import uuid

from fastapi import HTTPException, status

from app.adapters.queue.base import QueueAdapter
from app.adapters.storage.base import StorageAdapter
from app.core.config import Settings
from app.core.crypto import encrypt_audio_bytes
from app.models.complaint import Complaint
from app.models.enums import ProcessingState
from app.repositories.complaint_repo import ComplaintRepository
from app.services.upload_validation import validate_audio_upload


class ComplaintService:
    """Handles public voice complaint uploads and admin retry requests."""

    def __init__(
        self,
        *,
        complaint_repo: ComplaintRepository,
        storage: StorageAdapter,
        queue: QueueAdapter,
        settings: Settings,
    ) -> None:
        self._repo = complaint_repo
        self._storage = storage
        self._queue = queue
        self._settings = settings

    def submit_complaint(
        self,
        *,
        raw_bytes: bytes,
        filename: str | None,
        content_type: str | None,
        customer_name: str | None,
        customer_phone: str | None,
    ) -> Complaint:
        """Validate, encrypt, store audio, create DB record, and enqueue worker job."""
        validated = validate_audio_upload(
            raw_bytes=raw_bytes,
            filename=filename,
            content_type=content_type,
            max_upload_bytes=self._settings.max_upload_bytes,
        )

        complaint_id = uuid.uuid4()
        storage_key = f"complaints/{complaint_id}.enc"
        encrypted_blob = encrypt_audio_bytes(
            validated.raw_bytes,
            self._settings.AUDIO_ENCRYPTION_KEY,
        )
        saved_key = self._storage.save(storage_key, encrypted_blob)

        clean_name = customer_name.strip() if customer_name and customer_name.strip() else None
        clean_phone = customer_phone.strip() if customer_phone and customer_phone.strip() else None

        complaint = self._repo.create_uploaded(
            complaint_id=complaint_id,
            audio_path=saved_key,
            original_filename=validated.filename,
            mime_type=validated.mime_type,
            customer_name=clean_name,
            customer_phone=clean_phone,
        )
        self._queue.publish_state_event(str(complaint.id), ProcessingState.UPLOADED)
        self._queue.enqueue_complaint_pipeline(str(complaint.id))
        return complaint

    def retry_complaint(self, complaint_id: uuid.UUID) -> Complaint:
        """Re-enqueue a failed (or stuck) complaint for pipeline processing."""
        complaint = self._repo.get_by_id(complaint_id)
        if complaint is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Complaint not found.",
            )

        if complaint.processing_state in {
            ProcessingState.UPLOADED,
            ProcessingState.TRANSCRIBING,
            ProcessingState.ANALYZING,
        }:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Complaint is already queued or currently processing.",
            )

        updated = self._repo.reset_for_retry(complaint)
        self._queue.publish_state_event(str(updated.id), ProcessingState.UPLOADED)
        self._queue.enqueue_complaint_pipeline(str(updated.id))
        return updated
