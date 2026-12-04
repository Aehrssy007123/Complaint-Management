"""Pydantic schemas for complaint upload, listing, grouping, detail, history, and updates."""

from __future__ import annotations

import uuid
from datetime import datetime
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.models.enums import (
    ComplaintCategory,
    ComplaintPriority,
    ComplaintSentiment,
    ComplaintStatus,
    ProcessingState,
)
from app.schemas.common import PaginationMeta


class ComplaintSortField(StrEnum):
    """Supported sort orders for complaint listing."""

    CREATED_AT_DESC = "created_at_desc"
    CREATED_AT_ASC = "created_at_asc"
    PRIORITY_DESC = "priority_desc"
    PRIORITY_ASC = "priority_asc"
    SLA_DUE_AT_ASC = "sla_due_at_asc"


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


class ComplaintListItem(BaseModel):
    """Complaint summary item returned in list and grouped views (no raw audio_path)."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    original_filename: str
    mime_type: str
    language: str | None = None
    product: str | None = None
    category: ComplaintCategory | None = None
    summary: str | None = None
    priority: ComplaintPriority | None = None
    sentiment: ComplaintSentiment | None = None
    confidence: float | None = None
    needs_review: bool
    admin_corrected: bool
    status: ComplaintStatus
    processing_state: ProcessingState
    error_message: str | None = None
    sla_due_at: datetime | None = None
    created_at: datetime
    updated_at: datetime
    resolved_at: datetime | None = None


class ComplaintListResponse(BaseModel):
    """Paginated list of complaints."""

    items: list[ComplaintListItem]
    meta: PaginationMeta


class GroupedCategoryBucket(BaseModel):
    """Category bucket nested inside a product group."""

    category: str
    count: int = Field(..., ge=0)
    items: list[ComplaintListItem]


class GroupedProductBucket(BaseModel):
    """Product group containing category buckets sorted by count."""

    product: str
    total_count: int = Field(..., ge=0)
    categories: list[GroupedCategoryBucket]


class ComplaintGroupedResponse(BaseModel):
    """Complaints grouped hierarchically by Product -> Category."""

    groups: list[GroupedProductBucket]
    total: int = Field(..., ge=0)


class ComplaintDetailResponse(ComplaintListItem):
    """Full complaint detail payload including decrypted transcripts and AI audit snapshot."""

    transcript: str | None = None
    transcript_en: str | None = None
    transcript_segments: list[TranscriptSegmentSchema] | None = None
    customer_name: str | None = None
    customer_phone: str | None = None
    priority_reason: str | None = None
    ai_original: dict[str, Any] | None = None
    suggested_reply: str | None = None
    key_issues: list[str] | None = None
    prompt_version: str | None = None
    stt_model: str | None = None
    llm_model: str | None = None


class StatusUpdateRequest(BaseModel):
    """Request body for PATCH /api/v1/complaints/{id}/status."""

    model_config = ConfigDict(json_schema_extra={"example": {"status": "in_progress"}})

    status: ComplaintStatus = Field(..., description="Target operational status.")


class AnalysisCorrectionRequest(BaseModel):
    """Admin override payload for PATCH /api/v1/complaints/{id}/analysis."""

    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={
            "example": {
                "product": "GBRU",
                "category": "Manufacturing Issue",
                "priority": "High",
                "priority_reason": "Confirmed gas weld leak with safety risk.",
            }
        },
    )

    product: str | None = Field(default=None, min_length=1, max_length=120)
    category: ComplaintCategory | None = None
    priority: ComplaintPriority | None = None
    priority_reason: str | None = Field(default=None, min_length=1, max_length=400)
    summary: str | None = Field(default=None, min_length=1, max_length=600)
    sentiment: ComplaintSentiment | None = None
    needs_review: bool | None = None

    @model_validator(mode="after")
    def validate_non_empty_patch(self) -> AnalysisCorrectionRequest:
        """Ensure at least one analysis field is provided in the patch payload."""
        if all(
            getattr(self, field) is None
            for field in (
                "product",
                "category",
                "priority",
                "priority_reason",
                "summary",
                "sentiment",
                "needs_review",
            )
        ):
            raise ValueError("At least one field must be provided to update analysis.")
        return self


class StatusHistoryItem(BaseModel):
    """Single status transition entry."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    complaint_id: uuid.UUID
    from_status: ComplaintStatus | None = None
    to_status: ComplaintStatus
    changed_by: uuid.UUID | None = None
    changed_at: datetime


class AuditLogItem(BaseModel):
    """Single admin analysis correction audit record."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    complaint_id: uuid.UUID
    actor_id: uuid.UUID | None = None
    action: str
    changes: dict[str, Any]
    created_at: datetime


class ComplaintHistoryResponse(BaseModel):
    """Combined status transitions and admin audit trail for a complaint."""

    status_history: list[StatusHistoryItem]
    audit_log: list[AuditLogItem]


class SimilarComplaintItem(ComplaintListItem):
    """Similar / repeat complaint candidate with cosine similarity score."""

    similarity_score: float = Field(..., ge=0.0, le=1.0)


class SimilarComplaintsResponse(BaseModel):
    """Response payload for GET /api/v1/complaints/{id}/similar."""

    items: list[SimilarComplaintItem]
