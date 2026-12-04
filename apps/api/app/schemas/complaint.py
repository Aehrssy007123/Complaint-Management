"""Pydantic schemas for complaint upload, processing status, and transcription output."""

from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import ComplaintStatus, ProcessingState


class TranscriptSegmentSchema(BaseModel):
    """Single timestamped transcript segment."""

    start: float = Field(..., ge=0.0, description="Segment start offset in seconds.")
    end: float = Field(..., ge=0.0, description="Segment end offset in seconds.")
    text: str = Field(..., description="Spoken text in the segment.")


class ComplaintUploadResponse(BaseModel):
    """Immediate 202 Accepted response returned after audio upload or retry enqueue."""

    model_config = ConfigDict(
        from_attributes=True,
        json_schema_extra={
            "example": {
                "id": "5b6f3f2c-1c29-4f4c-8d47-9d72b9b5f102",
                "processing_state": "uploaded",
                "status": "pending",
                "created_at": "2026-12-04T17:45:00Z",
            }
        },
    )

    id: uuid.UUID = Field(..., description="Unique complaint identifier.")
    processing_state: ProcessingState = Field(..., description="Current pipeline processing state.")
    status: ComplaintStatus = Field(..., description="Current operational triage status.")
    created_at: datetime = Field(..., description="UTC timestamp when complaint was created.")
