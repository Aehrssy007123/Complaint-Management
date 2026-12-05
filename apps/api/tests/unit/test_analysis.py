"""Unit tests for LLM adapters, prompt loading, validation retry, normalization, and SLA."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from typing import Any

import pytest
from app.adapters.llm import (
    AnthropicLLMAdapter,
    LLMAdapter,
    LLMCompletionResult,
    OpenAILLMAdapter,
    create_llm_adapter,
)
from app.core.config import Settings
from app.models.enums import ComplaintCategory, ComplaintPriority
from app.prompts.loader import PromptLoadError, load_and_render_prompt
from app.services.analysis_service import (
    AnalysisService,
    AnalysisValidationError,
    compute_needs_review,
    compute_sla_due_at,
)
from app.services.pii_redaction import redact_phone_numbers
from app.services.product_catalog import get_product_catalog


class _SequenceLLM(LLMAdapter):
    """Test LLM double returning predefined responses and recording retry arguments."""

    def __init__(self, responses: list[str]) -> None:
        self._responses = responses
        self.calls: list[dict[str, Any]] = []

    def generate_json(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        previous_output: str | None = None,
        validation_error: str | None = None,
    ) -> LLMCompletionResult:
        idx = len(self.calls)
        self.calls.append(
            {
                "system_prompt": system_prompt,
                "user_prompt": user_prompt,
                "previous_output": previous_output,
                "validation_error": validation_error,
            }
        )
        return LLMCompletionResult(
            raw_text=self._responses[idx],
            model_name="anthropic:claude-3-5-sonnet-latest",
        )


def _settings(*, redact_pii: bool = True, confidence_threshold: float = 0.6) -> Settings:
    return Settings(
        _env_file=None,
        APP_ENV="test",
        DATABASE_URL="postgresql+psycopg://u:p@localhost:5432/db",
        REDIS_URL="redis://localhost:6379/0",
        JWT_SECRET="test-jwt-secret-at-least-32-chars-long",
        ADMIN_SEED_EMAIL="admin@shoption.in",
        ADMIN_SEED_PASSWORD="strongpassword123",
        DATA_ENCRYPTION_KEYS="MDEyMzQ1Njc4OWFiY2RlZjAxMjM0NTY3ODlhYmNkZWY=",
        AUDIO_ENCRYPTION_KEY="ZmVkY2JhOTg3NjU0MzIxMGZlZGNiYTk4NzY1NDMyMTA=",
        LLM_PROVIDER="openai",
        LLM_MODEL="gpt-4o-mini",
        OPENAI_API_KEY="sk-openai-test-key",
        PROMPT_VERSION="v1",
        CONFIDENCE_THRESHOLD=confidence_threshold,
        REDACT_PII_BEFORE_LLM=redact_pii,
        SLA_HIGH_HOURS=24,
        SLA_MEDIUM_HOURS=72,
        SLA_LOW_HOURS=168,
    )


def test_product_catalog_normalization() -> None:
    """Catalog maps aliases, Hindi/Marathi names, and compound strings, or returns Unknown."""
    catalog = get_product_catalog()
    assert catalog.normalize("GBRU") == "GBRU"
    assert catalog.normalize("गोबर गॅस") == "GBRU"
    assert catalog.normalize("Shoption GBRU 5kW Unit") == "GBRU"
    assert catalog.normalize("Nova Machine") == "NOVA"
    assert catalog.normalize("Soil Sensor") == "IoT Soil Moisture Sensor"
    assert catalog.normalize("Tractor Trailer XYZ") == "Unknown"
    assert catalog.normalize(None) == "Unknown"


def test_pii_redaction_masks_indian_and_international_phones() -> None:
    """Phone numbers are redacted prior to sending transcripts to LLM APIs."""
    text = "Call me back on +91 98765-43210 or 9123456789 regarding invoice #4421."
    redacted = redact_phone_numbers(text)
    assert "98765" not in redacted
    assert "9123456789" not in redacted
    assert "4421" in redacted
    assert redacted.count("[PHONE_REDACTED]") == 2


def test_prompt_loader_renders_v1_and_errors_on_missing_version() -> None:
    """Prompt loader substitutes catalog, language, and transcript placeholders."""
    rendered = load_and_render_prompt(
        prompt_version="v1",
        product_catalog_text="- `GBRU`",
        detected_language="Marathi",
        transcript_en="My GBRU unit has a gas leak.",
    )
    assert "Product Bug" in rendered.system_prompt
    assert "Manufacturing Issue" in rendered.system_prompt
    assert "`GBRU`" in rendered.system_prompt
    assert "Marathi" in rendered.user_prompt
    assert "My GBRU unit has a gas leak." in rendered.user_prompt

    with pytest.raises(PromptLoadError):
        load_and_render_prompt(
            prompt_version="v999",
            product_catalog_text="",
            detected_language="English",
            transcript_en="test",
        )


def test_analysis_retries_once_on_invalid_json_and_succeeds() -> None:
    """Invalid JSON or Pydantic error triggers one retry with validation feedback appended."""
    bad_json = '{"product": "Nova Machine", "category": "WrongCategory"}'
    good_json = json.dumps(
        {
            "product": "Nova Machine",
            "category": "Invoice Issue",
            "summary": (
                "Dealer charged extra GST on the NOVA invoice. "
                "Customer requests correction."
            ),
            "priority": "High",
            "priority_reason": "Billing/GST discrepancy reported by customer.",
            "sentiment": "Angry",
            "confidence": 0.88,
            "suggested_reply": "आम्ही तुमच्या बिलाची तपासणी करून त्वरित सुधारित प्रत पाठवतो.",
            "key_issues": ["Extra GST billed", "Incorrect GSTIN"],
        }
    )

    llm = _SequenceLLM([bad_json, good_json])
    service = AnalysisService(llm=llm, settings=_settings(redact_pii=True))

    created = datetime(2026, 12, 4, 12, 0, tzinfo=UTC)
    result = service.analyze(
        transcript_en="Dealer billed extra GST; call +91 9876543210.",
        detected_language="Marathi",
        created_at=created,
    )

    assert len(llm.calls) == 2
    assert llm.calls[0]["validation_error"] is None
    assert "9876543210" not in llm.calls[0]["user_prompt"]
    assert "[PHONE_REDACTED]" in llm.calls[0]["user_prompt"]
    assert llm.calls[1]["previous_output"] == bad_json
    assert llm.calls[1]["validation_error"] is not None

    assert result.product == "NOVA"
    assert result.analysis.category == ComplaintCategory.INVOICE_ISSUE
    assert result.analysis.priority == ComplaintPriority.HIGH
    assert result.needs_review is False
    assert result.sla_due_at == created + timedelta(hours=24)
    assert result.ai_original["product"] == "NOVA"
    assert result.prompt_version == "v1"


def test_analysis_fails_after_second_invalid_output_including_sentence_limit() -> None:
    """Repeated Pydantic failure (e.g. >2 sentences in summary) raises AnalysisValidationError."""
    three_sentence_payload = json.dumps(
        {
            "product": "Unknown",
            "category": "Product Bug",
            "summary": "Sentence one. Sentence two. Sentence three.",
            "priority": "Medium",
            "priority_reason": "Sensor reading issue.",
            "sentiment": "Neutral",
            "confidence": 0.7,
            "suggested_reply": "We are checking this.",
            "key_issues": ["App sync issue"],
        }
    )
    llm = _SequenceLLM([three_sentence_payload, "{not valid json"])
    service = AnalysisService(llm=llm, settings=_settings())

    with pytest.raises(AnalysisValidationError):
        service.analyze(transcript_en="Sensor shows zero.", detected_language="English")
    assert len(llm.calls) == 2


def test_needs_review_and_sla_rules() -> None:
    """needs_review triggers below threshold or Unknown product; SLA uses priority hours."""
    settings = _settings(confidence_threshold=0.6)
    assert compute_needs_review(
        confidence=0.59, normalized_product="GBRU", confidence_threshold=0.6
    )
    assert compute_needs_review(
        confidence=0.95, normalized_product="Unknown", confidence_threshold=0.6
    )
    assert not compute_needs_review(
        confidence=0.6, normalized_product="GBRU", confidence_threshold=0.6
    )

    ref = datetime(2026, 12, 4, 0, 0, tzinfo=UTC)
    assert compute_sla_due_at(
        priority=ComplaintPriority.HIGH, settings=settings, reference_time=ref
    ) == ref + timedelta(hours=24)
    assert compute_sla_due_at(
        priority=ComplaintPriority.MEDIUM, settings=settings, reference_time=ref
    ) == ref + timedelta(hours=72)
    assert compute_sla_due_at(
        priority=ComplaintPriority.LOW, settings=settings, reference_time=ref
    ) == ref + timedelta(hours=168)


def test_llm_adapters_and_factory_with_mock_clients() -> None:
    """Anthropic and OpenAI adapters format messages cleanly and switch via LLM_PROVIDER."""

    class _FakeAnthropicMessages:
        def create(self, **kwargs: Any) -> Any:
            assert kwargs["model"] == "claude-test-model"
            return SimpleNamespace(content=[SimpleNamespace(type="text", text='{"ok": true}')])

    ant_adapter = AnthropicLLMAdapter(
        api_key="sk-ant",
        model_name="claude-test-model",
        client=SimpleNamespace(messages=_FakeAnthropicMessages()),
    )
    ant_res = ant_adapter.generate_json(
        system_prompt="sys",
        user_prompt="usr",
        previous_output="bad",
        validation_error="err",
    )
    assert ant_res.model_name == "anthropic:claude-test-model"
    assert ant_res.raw_text == '{"ok": true}'

    class _FakeOpenAICompletions:
        def create(self, **kwargs: Any) -> Any:
            assert kwargs["model"] == "gpt-test-model"
            assert kwargs["response_format"] == {"type": "json_object"}
            return SimpleNamespace(
                choices=[SimpleNamespace(message=SimpleNamespace(content='{"ok": true}'))]
            )

    oa_adapter = OpenAILLMAdapter(
        api_key="sk-oa",
        model_name="gpt-test-model",
        client=SimpleNamespace(chat=SimpleNamespace(completions=_FakeOpenAICompletions())),
    )
    oa_res = oa_adapter.generate_json(system_prompt="sys", user_prompt="usr")
    assert oa_res.model_name == "openai:gpt-test-model"

    s_oa = _settings()
    assert isinstance(create_llm_adapter(s_oa), OpenAILLMAdapter)

    s_ant = Settings(
        _env_file=None,
        APP_ENV="test",
        DATABASE_URL="postgresql+psycopg://u:p@localhost:5432/db",
        REDIS_URL="redis://localhost:6379/0",
        JWT_SECRET="test-jwt-secret-at-least-32-chars-long",
        ADMIN_SEED_EMAIL="admin@shoption.in",
        ADMIN_SEED_PASSWORD="strongpassword123",
        DATA_ENCRYPTION_KEYS="MDEyMzQ1Njc4OWFiY2RlZjAxMjM0NTY3ODlhYmNkZWY=",
        AUDIO_ENCRYPTION_KEY="ZmVkY2JhOTg3NjU0MzIxMGZlZGNiYTk4NzY1NDMyMTA=",
        LLM_PROVIDER="anthropic",
        LLM_MODEL="claude-3-5-sonnet-latest",
        ANTHROPIC_API_KEY="sk-ant-test-key",
    )
    assert isinstance(create_llm_adapter(s_ant), AnthropicLLMAdapter)

    import httpx
    from app.adapters.llm import (
        GeminiLLMAdapter,
        LLMAuthError,
        LLMModelNotFoundError,
        LLMRateLimitError,
        LLMTimeoutError,
        MockLLMAdapter,
    )

    class _FakeHttpResponse:
        def __init__(self, status_code: int, payload: dict[str, Any]) -> None:
            self.status_code = status_code
            self._payload = payload
            self.text = json.dumps(payload)

        def json(self) -> dict[str, Any]:
            return self._payload

    class _FakeHttpxClient:
        def __init__(self, responses: list[Any]) -> None:
            self._responses = responses
            self.calls: list[dict[str, Any]] = []

        def post(self, url: str, **kwargs: Any) -> Any:
            self.calls.append({"url": url, **kwargs})
            item = self._responses.pop(0)
            if isinstance(item, Exception):
                raise item
            return item

    fake_gem_client = _FakeHttpxClient(
        [
            _FakeHttpResponse(
                200,
                {"candidates": [{"content": {"parts": [{"text": '{"ok": true}'}]}}]},
            ),
            _FakeHttpResponse(401, {"error": {"message": "API key invalid"}}),
            _FakeHttpResponse(429, {"error": {"message": "Quota exceeded"}}),
            _FakeHttpResponse(404, {"error": {"message": "Model not found"}}),
            httpx.ReadTimeout("timed out"),
        ]
    )
    gem_adapter = GeminiLLMAdapter(
        api_key="AIzaTestGeminiKey123",
        model_name="gemini-2.5-flash",
        timeout_seconds=30,
        client=fake_gem_client,
    )
    gem_res = gem_adapter.generate_json(
        system_prompt="sys",
        user_prompt="usr",
        previous_output="bad",
        validation_error="err",
    )
    assert gem_res.model_name == "gemini:gemini-2.5-flash"
    assert gem_res.raw_text == '{"ok": true}'
    assert fake_gem_client.calls[0]["headers"]["x-goog-api-key"] == "AIzaTestGeminiKey123"
    assert fake_gem_client.calls[0]["json"]["generationConfig"]["responseMimeType"] == (
        "application/json"
    )
    assert len(fake_gem_client.calls[0]["json"]["contents"]) == 3

    with pytest.raises(LLMAuthError):
        gem_adapter.generate_json(system_prompt="s", user_prompt="u")
    with pytest.raises(LLMRateLimitError):
        gem_adapter.generate_json(system_prompt="s", user_prompt="u")
    with pytest.raises(LLMModelNotFoundError):
        gem_adapter.generate_json(system_prompt="s", user_prompt="u")
    with pytest.raises(LLMTimeoutError):
        gem_adapter.generate_json(system_prompt="s", user_prompt="u")

    s_gem = Settings(
        _env_file=None,
        APP_ENV="test",
        DATABASE_URL="postgresql+psycopg://u:p@localhost:5432/db",
        REDIS_URL="redis://localhost:6379/0",
        JWT_SECRET="test-jwt-secret-at-least-32-chars-long",
        ADMIN_SEED_EMAIL="admin@shoption.in",
        ADMIN_SEED_PASSWORD="strongpassword123",
        DATA_ENCRYPTION_KEYS="MDEyMzQ1Njc4OWFiY2RlZjAxMjM0NTY3ODlhYmNkZWY=",
        AUDIO_ENCRYPTION_KEY="ZmVkY2JhOTg3NjU0MzIxMGZlZGNiYTk4NzY1NDMyMTA=",
        LLM_PROVIDER="gemini",
        LLM_MODEL="gemini-2.5-flash",
        GEMINI_API_KEY="AIzaTestGeminiKey123",
    )
    assert isinstance(create_llm_adapter(s_gem), GeminiLLMAdapter)

    s_mock = Settings(
        _env_file=None,
        APP_ENV="test",
        DATABASE_URL="postgresql+psycopg://u:p@localhost:5432/db",
        REDIS_URL="redis://localhost:6379/0",
        JWT_SECRET="test-jwt-secret-at-least-32-chars-long",
        ADMIN_SEED_EMAIL="admin@shoption.in",
        ADMIN_SEED_PASSWORD="strongpassword123",
        DATA_ENCRYPTION_KEYS="MDEyMzQ1Njc4OWFiY2RlZjAxMjM0NTY3ODlhYmNkZWY=",
        AUDIO_ENCRYPTION_KEY="ZmVkY2JhOTg3NjU0MzIxMGZlZGNiYTk4NzY1NDMyMTA=",
        LLM_PROVIDER="mock",
        LLM_MODEL="mock",
    )
    mock_adapter = create_llm_adapter(s_mock)
    assert isinstance(mock_adapter, MockLLMAdapter)
    mock_analyzed = AnalysisService(llm=mock_adapter, settings=s_mock).analyze(
        transcript_en="Gas is leaking from my GBRU weld.",
        detected_language="English",
    )
    assert mock_analyzed.product == "GBRU"
    assert mock_analyzed.analysis.category == ComplaintCategory.MANUFACTURING_ISSUE
    assert mock_analyzed.analysis.priority == ComplaintPriority.HIGH
    assert mock_analyzed.llm_model == "mock:mock"
