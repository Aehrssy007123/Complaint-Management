"""Unit tests for centralized configuration loading and fail-fast validation."""

from __future__ import annotations

from pathlib import Path

import pytest
from app.core.config import ConfigurationError, Settings, get_settings
from app.core.logging import redact_sensitive_text


def test_settings_loads_valid_env_file(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Valid `.env` file produces typed Settings with derived helpers."""
    for var in (
        "APP_ENV",
        "DATABASE_URL",
        "REDIS_URL",
        "JWT_SECRET",
        "ADMIN_SEED_EMAIL",
        "ADMIN_SEED_PASSWORD",
        "DATA_ENCRYPTION_KEYS",
        "AUDIO_ENCRYPTION_KEY",
        "LLM_PROVIDER",
        "LLM_MODEL",
        "ANTHROPIC_API_KEY",
        "MAX_UPLOAD_MB",
    ):
        monkeypatch.delenv(var, raising=False)

    env_file = tmp_path / ".env"
    env_file.write_text(
        "\n".join(
            [
                "APP_ENV=local",
                "DATABASE_URL=postgresql+psycopg://u:p@localhost:5432/db",
                "REDIS_URL=redis://localhost:6379/0",
                "JWT_SECRET=super-secret-key-at-least-32-chars",
                "ADMIN_SEED_EMAIL=admin@shoption.in",
                "ADMIN_SEED_PASSWORD=strongpassword123",
                "DATA_ENCRYPTION_KEYS=key1,key2",
                "AUDIO_ENCRYPTION_KEY=key_audio",
                "LLM_PROVIDER=anthropic",
                "LLM_MODEL=claude-3-5-sonnet-latest",
                "ANTHROPIC_API_KEY=sk-ant-valid",
                "MAX_UPLOAD_MB=10",
            ]
        ),
        encoding="utf-8",
    )

    settings = Settings(_env_file=str(env_file))  # type: ignore[call-arg]
    assert settings.data_encryption_key_list == ["key1", "key2"]
    assert settings.max_upload_bytes == 10 * 1024 * 1024
    assert settings.CONFIDENCE_THRESHOLD == 0.6


def test_settings_fails_fast_when_required_variable_missing(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Missing required variables trigger a clear ConfigurationError."""
    for var in (
        "DATABASE_URL",
        "REDIS_URL",
        "JWT_SECRET",
        "ADMIN_SEED_EMAIL",
        "ADMIN_SEED_PASSWORD",
        "DATA_ENCRYPTION_KEYS",
        "AUDIO_ENCRYPTION_KEY",
        "LLM_MODEL",
        "ANTHROPIC_API_KEY",
    ):
        monkeypatch.delenv(var, raising=False)

    empty_env = tmp_path / ".env"
    empty_env.write_text("APP_ENV=local\n", encoding="utf-8")

    monkeypatch.setattr("app.core.config.Settings.model_config", {
        **Settings.model_config,
        "env_file": str(empty_env),
    })
    get_settings.cache_clear()

    with pytest.raises(ConfigurationError) as exc_info:
        get_settings()

    message = str(exc_info.value)
    assert "Invalid or missing environment configuration" in message
    assert "DATABASE_URL" in message
    get_settings.cache_clear()


def test_settings_fails_when_anthropic_key_missing_for_anthropic_provider(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Provider-specific key validation rejects empty API key."""
    monkeypatch.setenv("ANTHROPIC_API_KEY", "")
    env_file = tmp_path / ".env"
    env_file.write_text(
        "\n".join(
            [
                "DATABASE_URL=postgresql+psycopg://u:p@localhost:5432/db",
                "REDIS_URL=redis://localhost:6379/0",
                "JWT_SECRET=super-secret-key-at-least-32-chars",
                "ADMIN_SEED_EMAIL=admin@shoption.in",
                "ADMIN_SEED_PASSWORD=strongpassword123",
                "DATA_ENCRYPTION_KEYS=key1",
                "AUDIO_ENCRYPTION_KEY=key_audio",
                "LLM_PROVIDER=anthropic",
                "LLM_MODEL=claude-3-5-sonnet-latest",
                "ANTHROPIC_API_KEY=",
            ]
        ),
        encoding="utf-8",
    )

    with pytest.raises(ValueError, match="ANTHROPIC_API_KEY"):
        Settings(_env_file=str(env_file))  # type: ignore[call-arg]


def test_logging_redacts_phones_and_secrets() -> None:
    """Log redaction masks phone numbers and API keys."""
    raw = "Caller +91 9876543210 failed with token sk-ant-secret123456"
    redacted = redact_sensitive_text(raw)
    assert "9876543210" not in redacted
    assert "sk-ant-secret123456" not in redacted
    assert "[REDACTED_PHONE]" in redacted
    assert "[REDACTED_SECRET]" in redacted
