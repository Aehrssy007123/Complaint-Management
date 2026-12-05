"""Deterministic offline Mock LLM adapter for local development and testing."""

from __future__ import annotations

import json
from collections import deque

from app.adapters.llm.base import LLMAdapter, LLMCompletionResult


class MockLLMAdapter(LLMAdapter):
    """Returns deterministic schema-valid JSON without making external network calls."""

    def __init__(
        self,
        *,
        model_name: str = "mock",
        responses: list[str] | None = None,
    ) -> None:
        self._model_name = model_name or "mock"
        self._queued: deque[str] = deque(responses or [])

    def generate_json(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        previous_output: str | None = None,
        validation_error: str | None = None,
    ) -> LLMCompletionResult:
        """Return deterministic valid JSON for health probes and complaint analysis."""
        if self._queued:
            return LLMCompletionResult(
                raw_text=self._queued.popleft(),
                model_name=f"mock:{self._model_name}",
            )

        if user_prompt.strip().lower() == "ping" and '"status"' in system_prompt:
            return LLMCompletionResult(
                raw_text=json.dumps({"status": "ok"}),
                model_name=f"mock:{self._model_name}",
            )

        lower = user_prompt.lower()
        product = "Unknown"
        if "gbru" in lower or "biogas" in lower:
            product = "GBRU"
        elif "nova" in lower:
            product = "NOVA"
        elif "solar pump" in lower:
            product = "Solar Pump Controller"
        elif "chaff" in lower:
            product = "Electric Chaff Cutter"
        elif "sprayer" in lower:
            product = "Power Sprayer Unit"
        elif "moisture" in lower or "soil" in lower:
            product = "IoT Soil Moisture Sensor"
        elif "smart controller" in lower or "iot" in lower:
            product = "IoT Smart Controller"

        category = "Manufacturing Issue"
        priority = "Medium"
        priority_reason = "Operational issue requiring standard support follow-up."
        sentiment = "Frustrated"
        key_issues = ["Product quality concern"]

        if any(tok in lower for tok in ("leak", "spark", "shock", "fire", "crack", "weld")):
            category = "Manufacturing Issue"
            priority = "High"
            priority_reason = "Potential safety or hardware defect requires urgent inspection."
            sentiment = "Angry"
            key_issues = ["Hardware defect or safety risk"]
        elif any(tok in lower for tok in ("invoice", "bill", "gst", "overcharg", "tax")):
            category = "Invoice Issue"
            priority = "High"
            priority_reason = "Billing or GST discrepancy requires finance correction."
            key_issues = ["Invoice billing discrepancy"]
        elif any(tok in lower for tok in ("late", "delay", "transit", "deliver", "arrived")):
            category = "Late Delivery"
            priority = "Medium"
            priority_reason = "Shipment delay requires logistics tracking update."
            key_issues = ["Delivery timeline delay"]
        elif any(tok in lower for tok in ("bolt", "assemble", "assembly", "bracket", "manual")):
            category = "Assembling Issue"
            priority = "Low"
            priority_reason = "Assembly or missing hardware clarification requested."
            sentiment = "Neutral"
            key_issues = ["Assembly guidance or missing fastener"]
        elif any(tok in lower for tok in ("bug", "firmware", "disconnect", "sensor", "app")):
            category = "Product Bug"
            priority = "Medium"
            priority_reason = "Software or telemetry issue needs troubleshooting."
            key_issues = ["Firmware or telemetry issue"]

        payload = {
            "product": product,
            "category": category,
            "summary": (
                f"Customer reported a {category.lower()} regarding {product}. "
                "Operations review has been queued."
            ),
            "priority": priority,
            "priority_reason": priority_reason,
            "sentiment": sentiment,
            "confidence": 0.85 if product != "Unknown" else 0.45,
            "suggested_reply": (
                f"Thank you for contacting Shoption regarding {product}. "
                "Our support team is reviewing your complaint and will update you shortly."
            ),
            "key_issues": key_issues,
        }
        return LLMCompletionResult(
            raw_text=json.dumps(payload),
            model_name=f"mock:{self._model_name}",
        )
