"""Complaint intake and processing retry endpoints."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, UploadFile, status

from app.core.config import Settings, get_settings
from app.core.dependencies import (
    enforce_upload_rate_limit,
    get_complaint_service,
    get_current_user,
)
from app.models.user import User
from app.schemas.complaint import ComplaintUploadResponse
from app.services.complaint_service import ComplaintService

router = APIRouter(prefix="/complaints", tags=["complaints"])


@router.post(
    "",
    response_model=ComplaintUploadResponse,
    status_code=status.HTTP_202_ACCEPTED,
    dependencies=[Depends(enforce_upload_rate_limit)],
    summary="Upload voice complaint recording",
    description=(
        "Public, rate-limited endpoint that validates audio size and magic bytes, "
        "encrypts audio at rest with AES-256-GCM, stores a complaint record in "
        "`uploaded` state, and queues background transcription and analysis."
    ),
)
async def upload_complaint(
    complaint_service: Annotated[ComplaintService, Depends(get_complaint_service)],
    settings: Annotated[Settings, Depends(get_settings)],
    audio: Annotated[
        UploadFile,
        File(description="Audio recording (wav, mp3, m4a, ogg, webm, flac)."),
    ],
    customer_name: Annotated[str | None, Form(max_length=120)] = None,
    customer_phone: Annotated[str | None, Form(max_length=32)] = None,
) -> ComplaintUploadResponse:
    """Accept an audio upload, encrypt at rest, and return 202 Accepted immediately."""
    # Read up to max_upload_bytes + 1 so oversized payloads are rejected without OOM.
    raw_bytes = await audio.read(settings.max_upload_bytes + 1)
    complaint = complaint_service.submit_complaint(
        raw_bytes=raw_bytes,
        filename=audio.filename,
        content_type=audio.content_type,
        customer_name=customer_name,
        customer_phone=customer_phone,
    )
    return ComplaintUploadResponse.model_validate(complaint)


@router.post(
    "/{complaint_id}/retry",
    response_model=ComplaintUploadResponse,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Retry failed complaint processing",
    description="Re-queues a failed complaint for background transcription and analysis.",
)
def retry_complaint(
    complaint_id: uuid.UUID,
    complaint_service: Annotated[ComplaintService, Depends(get_complaint_service)],
    _: Annotated[User, Depends(get_current_user)],
) -> ComplaintUploadResponse:
    """Re-enqueue a failed complaint for processing."""
    complaint = complaint_service.retry_complaint(complaint_id)
    return ComplaintUploadResponse.model_validate(complaint)
