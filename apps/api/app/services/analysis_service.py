"""Structured LLM complaint analysis, validation retry, normalization, and SLA calculation."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from pydantic import ValidationError

from app.adapters.llm.base import LLMAdapter, LLMError
from app.core.config import Settings
from app.models.enums import ComplaintPriority
from app.prompts.loader import load_and_render_prompt
from app.schemas.analysis import ComplaintAnalysisOutput
from app.services.pii_redaction import redact_phone_numbers
from app.services.product_catalog import ProductCatalog, get_product_catalog

_CODE_FENCE_RE = re.compile(r"^```(?:json)?\s*|\s*```$", re.IGNORECASE)


class AnalysisValidationError(LLMError):
    """Raised when LLM output fails JSON/Pydantic validation even after retry."""


@dataclass(frozen=True)
class AnalyzedComplaintResult:
    """Post-processed AI analysis ready for DB persistence."""

    product: str
    analysis: ComplaintAnalysisOutput
    needs_review: bool
    sla_due_at: datetime
    ai_original: dict[str, Any]
    prompt_version: str
    llm_model: str


def strip_json_fences(raw_text: str) -> str:
    """Remove optional outer Markdown code fences from model JSON responses."""
    cleaned = raw_text.strip()
    if cleaned.startswith("```"):
        cleaned = _CODE_FENCE_RE.sub("", cleaned).strip()
    return cleaned


def compute_sla_due_at(
    *,
    priority: ComplaintPriority,
    settings: Settings,
    reference_time: datetime | None = None,
) -> datetime:
    """Compute SLA deadline from priority and configured SLA_*_HOURS."""
    base = reference_time or datetime.now(UTC)
    hours_by_priority = {
        ComplaintPriority.HIGH: settings.SLA_HIGH_HOURS,
        ComplaintPriority.MEDIUM: settings.SLA_MEDIUM_HOURS,
        ComplaintPriority.LOW: settings.SLA_LOW_HOURS,
    }
    return base + timedelta(hours=hours_by_priority[priority])


def compute_needs_review(
    *,
    confidence: float,
    normalized_product: str,
    confidence_threshold: float,
) -> bool:
    """Flag complaint for manual review when confidence is low or product is Unknown."""
    return confidence < confidence_threshold or normalized_product == "Unknown"


class AnalysisService:
    """Runs versioned LLM analysis, single-retry schema validation, normalization, and SLA."""

    def __init__(
        self,
        *,
        llm: LLMAdapter,
        settings: Settings,
        catalog: ProductCatalog | None = None,
    ) -> None:
        self._llm = llm
        self._settings = settings
        self._catalog = catalog or get_product_catalog()

    def _parse_and_validate(self, raw_text: str) -> ComplaintAnalysisOutput:
        cleaned = strip_json_fences(raw_text)
        data = json.loads(cleaned)
        return ComplaintAnalysisOutput.model_validate(data)

    def analyze(
        self,
        *,
        transcript_en: str,
        detected_language: str,
        created_at: datetime | None = None,
    ) -> AnalyzedComplaintResult:
        """Analyze English transcript with retry-once on JSON/schema validation failure."""
        llm_input = (
            redact_phone_numbers(transcript_en)
            if self._settings.REDACT_PII_BEFORE_LLM
            else transcript_en
        )

        rendered = load_and_render_prompt(
            prompt_version=self._settings.PROMPT_VERSION,
            product_catalog_text=self._catalog.format_for_prompt(),
            detected_language=detected_language,
            transcript_en=llm_input,
        )

        first_completion = self._llm.generate_json(
            system_prompt=rendered.system_prompt,
            user_prompt=rendered.user_prompt,
        )

        completion_model = first_completion.model_name
        try:
            validated = self._parse_and_validate(first_completion.raw_text)
        except (json.JSONDecodeError, ValidationError, ValueError) as first_exc:
            # Retry ONCE appending the exact validation error.
            retry_completion = self._llm.generate_json(
                system_prompt=rendered.system_prompt,
                user_prompt=rendered.user_prompt,
                previous_output=first_completion.raw_text,
                validation_error=str(first_exc),
            )
            completion_model = retry_completion.model_name
            try:
                validated = self._parse_and_validate(retry_completion.raw_text)
            except (json.JSONDecodeError, ValidationError, ValueError) as second_exc:
                raise AnalysisValidationError(
                    "AI analysis failed schema validation after retry."
                ) from second_exc

        normalized_product = self._catalog.normalize(validated.product)
        needs_review = compute_needs_review(
            confidence=validated.confidence,
            normalized_product=normalized_product,
            confidence_threshold=self._settings.CONFIDENCE_THRESHOLD,
        )
        sla_due_at = compute_sla_due_at(
            priority=validated.priority,
            settings=self._settings,
            reference_time=created_at,
        )

        ai_original: dict[str, Any] = {
            "product": normalized_product,
            "raw_product": validated.product,
            "category": validated.category.value,
            "summary": validated.summary,
            "priority": validated.priority.value,
            "priority_reason": validated.priority_reason,
            "sentiment": validated.sentiment.value,
            "confidence": validated.confidence,
            "suggested_reply": validated.suggested_reply,
            "key_issues": validated.key_issues,
            "needs_review": needs_review,
        }

        return AnalyzedComplaintResult(
            product=normalized_product,
            analysis=validated,
            needs_review=needs_review,
            sla_due_at=sla_due_at,
            ai_original=ai_original,
            prompt_version=rendered.version,
            llm_model=completion_model,
        )
