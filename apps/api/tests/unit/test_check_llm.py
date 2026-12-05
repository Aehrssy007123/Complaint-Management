"""Unit tests for `scripts/check_llm.py` verification helper."""

from __future__ import annotations

from app.adapters.llm import (
    LLMAdapter,
    LLMAuthError,
    LLMCompletionResult,
    LLMModelNotFoundError,
    LLMRateLimitError,
)
from app.core.config import Settings
from scripts.check_llm import run_llm_check

_KEY_A = "MDEyMzQ1Njc4OWFiY2RlZjAxMjM0NTY3ODlhYmNkZWY="
_KEY_B = "ZmVkY2JhOTg3NjU0MzIxMGZlZGNiYTk4NzY1NDMyMTA="


def _settings(
    *,
    app_env: str = "test",
    model: str = "gpt-4o-mini",
    api_key: str = "sk-real-secret-1234567890",
) -> Settings:
    return Settings(
        _env_file=None,
        APP_ENV=app_env,  # type: ignore[arg-type]
        DATABASE_URL="postgresql+psycopg://u:p@localhost:5432/db",
        REDIS_URL="redis://localhost:6379/0",
        JWT_SECRET="test-jwt-secret-at-least-32-chars-long",
        ADMIN_SEED_EMAIL="admin@shoption.in",
        ADMIN_SEED_PASSWORD="strongpassword123",
        DATA_ENCRYPTION_KEYS=_KEY_A,
        AUDIO_ENCRYPTION_KEY=_KEY_B,
        LLM_PROVIDER="openai",
        LLM_MODEL=model,
        OPENAI_API_KEY=api_key,
    )


class _OkAdapter(LLMAdapter):
    def generate_json(self, **kwargs: object) -> LLMCompletionResult:
        del kwargs
        return LLMCompletionResult(raw_text='{"status": "ok"}', model_name="openai:gpt-4o-mini")


class _FailingAdapter(LLMAdapter):
    def __init__(self, exc: Exception) -> None:
        self._exc = exc

    def generate_json(self, **kwargs: object) -> LLMCompletionResult:
        del kwargs
        raise self._exc


def test_check_llm_prints_ok_on_success() -> None:
    """run_llm_check returns (True, 'LLM OK') when configured LLM succeeds."""
    ok, msg = run_llm_check(settings=_settings(), adapter=_OkAdapter())
    assert ok is True
    assert msg == "LLM OK"


def test_check_llm_reports_safe_errors_without_leaking_key() -> None:
    """Auth, quota, and wrong-model errors are surfaced clearly without leaking the API key."""
    secret = "sk-real-secret-1234567890"
    settings = _settings(api_key=secret)

    ok_auth, msg_auth = run_llm_check(
        settings=settings,
        adapter=_FailingAdapter(LLMAuthError(f"Invalid key {secret}")),
    )
    assert ok_auth is False
    assert secret not in msg_auth
    assert "Invalid key" in msg_auth

    ok_quota, msg_quota = run_llm_check(
        settings=settings,
        adapter=_FailingAdapter(LLMRateLimitError("OpenAI billing/quota exceeded")),
    )
    assert ok_quota is False
    assert "billing/quota" in msg_quota

    ok_model, msg_model = run_llm_check(
        settings=settings,
        adapter=_FailingAdapter(LLMModelNotFoundError("Wrong model name: bad-model")),
    )
    assert ok_model is False
    assert "Wrong model name" in msg_model

    ok_unset, msg_unset = run_llm_check(
        settings=_settings(app_env="local", model="set-me"),
        adapter=_OkAdapter(),
    )
    assert ok_unset is False
    assert "set-me" in msg_unset


def test_check_llm_supports_mock_and_gemini_providers() -> None:
    """Mock succeeds offline and Gemini checks placeholder/secret redaction."""
    mock_settings = Settings(
        _env_file=None,
        APP_ENV="local",
        DATABASE_URL="postgresql+psycopg://u:p@localhost:5432/db",
        REDIS_URL="redis://localhost:6379/0",
        JWT_SECRET="test-jwt-secret-at-least-32-chars-long",
        ADMIN_SEED_EMAIL="admin@shoption.in",
        ADMIN_SEED_PASSWORD="strongpassword123",
        DATA_ENCRYPTION_KEYS=_KEY_A,
        AUDIO_ENCRYPTION_KEY=_KEY_B,
        LLM_PROVIDER="mock",
        LLM_MODEL="mock",
    )
    ok_mock, msg_mock = run_llm_check(settings=mock_settings)
    assert ok_mock is True
    assert msg_mock == "LLM OK"

    gem_placeholder = Settings(
        _env_file=None,
        APP_ENV="local",
        DATABASE_URL="postgresql+psycopg://u:p@localhost:5432/db",
        REDIS_URL="redis://localhost:6379/0",
        JWT_SECRET="test-jwt-secret-at-least-32-chars-long",
        ADMIN_SEED_EMAIL="admin@shoption.in",
        ADMIN_SEED_PASSWORD="strongpassword123",
        DATA_ENCRYPTION_KEYS=_KEY_A,
        AUDIO_ENCRYPTION_KEY=_KEY_B,
        LLM_PROVIDER="gemini",
        LLM_MODEL="gemini-2.5-flash",
        GEMINI_API_KEY="gemini-replace-me",
    )
    ok_placeholder, msg_placeholder = run_llm_check(settings=gem_placeholder)
    assert ok_placeholder is False
    assert "gemini" in msg_placeholder

    gem_secret = "AIzaSecretGeminiKey99999"
    gem_settings = Settings(
        _env_file=None,
        APP_ENV="test",
        DATABASE_URL="postgresql+psycopg://u:p@localhost:5432/db",
        REDIS_URL="redis://localhost:6379/0",
        JWT_SECRET="test-jwt-secret-at-least-32-chars-long",
        ADMIN_SEED_EMAIL="admin@shoption.in",
        ADMIN_SEED_PASSWORD="strongpassword123",
        DATA_ENCRYPTION_KEYS=_KEY_A,
        AUDIO_ENCRYPTION_KEY=_KEY_B,
        LLM_PROVIDER="gemini",
        LLM_MODEL="gemini-2.5-flash",
        GEMINI_API_KEY=gem_secret,
    )
    ok_gem, msg_gem = run_llm_check(
        settings=gem_settings,
        adapter=_FailingAdapter(LLMAuthError(f"Invalid key {gem_secret}")),
    )
    assert ok_gem is False
    assert gem_secret not in msg_gem
    assert "[REDACTED_SECRET]" in msg_gem
