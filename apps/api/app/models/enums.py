"""Domain enums shared between ORM models, schemas, and services."""

from __future__ import annotations

from enum import StrEnum


class ComplaintCategory(StrEnum):
    """Fixed five-category complaint taxonomy."""

    LATE_DELIVERY = "Late Delivery"
    PRODUCT_BUG = "Product Bug"
    MANUFACTURING_ISSUE = "Manufacturing Issue"
    INVOICE_ISSUE = "Invoice Issue"
    ASSEMBLING_ISSUE = "Assembling Issue"


class ComplaintPriority(StrEnum):
    """Complaint triage priority levels."""

    LOW = "Low"
    MEDIUM = "Medium"
    HIGH = "High"


class ComplaintSentiment(StrEnum):
    """Detected caller sentiment levels."""

    ANGRY = "Angry"
    FRUSTRATED = "Frustrated"
    NEUTRAL = "Neutral"
    SATISFIED = "Satisfied"


class ComplaintStatus(StrEnum):
    """Operational resolution status values."""

    PENDING = "pending"
    IN_PROGRESS = "in_progress"
    RESOLVED = "resolved"


class ProcessingState(StrEnum):
    """Asynchronous AI pipeline processing states."""

    UPLOADED = "uploaded"
    TRANSCRIBING = "transcribing"
    ANALYZING = "analyzing"
    DONE = "done"
    FAILED = "failed"
