"""Strict Pydantic v2 schema for structured LLM complaint analysis output."""

from __future__ import annotations

import re

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.enums import ComplaintCategory, ComplaintPriority, ComplaintSentiment

_SENTENCE_SPLIT_RE = re.compile(r"(?<!\d)[.!?]+(?:\s+|$)")


def count_sentences(text: str) -> int:
    """Count non-empty sentences in an English summary."""
    parts = [part.strip() for part in _SENTENCE_SPLIT_RE.split(text.strip()) if part.strip()]
    return len(parts)


class ComplaintAnalysisOutput(BaseModel):
    """Validated JSON output expected from the LLM complaint analysis prompt."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    product: str = Field(
        ...,
        min_length=1,
        max_length=120,
        description="Product mentioned in the complaint, or 'Unknown' if unclear.",
    )
    category: ComplaintCategory = Field(
        ...,
        description="Exact complaint category from the five-value taxonomy.",
    )
    summary: str = Field(
        ...,
        min_length=5,
        max_length=600,
        description="Concise English summary (maximum 2 sentences).",
    )
    priority: ComplaintPriority = Field(
        ...,
        description="Triage priority level (Low | Medium | High).",
    )
    priority_reason: str = Field(
        ...,
        min_length=3,
        max_length=400,
        description="Justification referencing transcript facts and priority rules.",
    )
    sentiment: ComplaintSentiment = Field(
        ...,
        description="Caller sentiment (Angry | Frustrated | Neutral | Satisfied).",
    )
    confidence: float = Field(
        ...,
        ge=0.0,
        le=1.0,
        description="Model confidence score between 0.0 and 1.0.",
    )
    suggested_reply: str = Field(
        ...,
        min_length=5,
        max_length=1000,
        description="Polite response in the customer's detected language.",
    )
    key_issues: list[str] = Field(
        ...,
        min_length=1,
        max_length=10,
        description="Bullet list of specific issues extracted from the transcript.",
    )

    @field_validator("summary")
    @classmethod
    def validate_max_two_sentences(cls, value: str) -> str:
        """Enforce the maximum two-sentence limit on the English summary."""
        if count_sentences(value) > 2:
            raise ValueError("summary must contain at most 2 sentences.")
        return value

    @field_validator("key_issues")
    @classmethod
    def validate_non_empty_issues(cls, items: list[str]) -> list[str]:
        """Strip items and ensure at least one non-empty issue string exists."""
        cleaned = [item.strip() for item in items if item.strip()]
        if not cleaned:
            raise ValueError("key_issues must contain at least one non-empty issue.")
        return cleaned
