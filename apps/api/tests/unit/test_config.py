"""Unit tests for centralized configuration loading and fail-fast startup guards."""

from __future__ import annotations

from pathlib import Path

import pytest
from app.core.config import ConfigurationError, Settings, get_settings
from app.core.logging import redact_sensitive_text

_KEY_A = "MDEyMzQ1Njc4OWFiY2RlZjAxMjM0NTY3ODlhYmNkZWY="
_KEY_B = "ZmVkY2JhOTg3NjU0MzIxMGZlZGNiYTk4NzY1NDMyMTA="


def _base_non_local_env(overrides: dict[str, str] | None = None) -> str:
    values = {
        "APP_ENV": "production",
        "DATABASE_URL": "postgresql+psycopg://u:strongpass@localhost:5432/db",
        "REDIS_URL": "redis://localhost:6379/0",
        "JWT_SECRET": "super-secret-key-at-least-32-chars",
        "ADMIN_SEED_EMAIL": "admin@shoption.in",
        "ADMIN_SEED_PASSWORD": "strongpassword123",
        "DATA_ENCRYPTION_KEYS": _KEY_A,
        "AUDIO_ENCRYPTION_KEY": _KEY_B,
        "LLM_PROVIDER": "openai",
        "LLM_MODEL": "gpt-4o-mini",
        "OPENAI_API_KEY": "sk-proj-valid-test-token",
    }
    if overrides:
        values.update(overrides)
    return "\n".join(f"{k}={v}" for k, v in values.items())


def test_settings_loads_valid_env_file(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Valid `.env` file produces typed Settings with OpenAI as default LLM provider."""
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
        "LLM_TIMEOUT_SECONDS",
        "OPENAI_API_KEY",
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
                f"DATA_ENCRYPTION_KEYS={_KEY_A},{_KEY_B}",
                "AUDIO_ENCRYPTION_KEY=key_audio_distinct",
                "LLM_MODEL=gpt-4o-mini",
                "OPENAI_API_KEY=sk-valid",
                "MAX_UPLOAD_MB=10",
            ]
        ),
        encoding="utf-8",
    )

    settings = Settings(_env_file=str(env_file))  # type: ignore[call-arg]
    assert settings.LLM_PROVIDER == "openai"
    assert settings.LLM_TIMEOUT_SECONDS == 60
    assert settings.data_encryption_key_list == [_KEY_A, _KEY_B]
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
        "OPENAI_API_KEY",
        "ANTHROPIC_API_KEY",
    ):
        monkeypatch.delenv(var, raising=False)

    empty_env = tmp_path / ".env"
    empty_env.write_text("APP_ENV=local\n", encoding="utf-8")

    monkeypatch.setattr(
        "app.core.config.Settings.model_config",
        {**Settings.model_config, "env_file": str(empty_env)},
    )
    get_settings.cache_clear()

    with pytest.raises(ConfigurationError) as exc_info:
        get_settings()

    message = str(exc_info.value)
    assert "Invalid or missing environment configuration" in message
    assert "DATABASE_URL" in message
    get_settings.cache_clear()


def test_settings_fails_when_provider_api_key_missing(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Provider-specific key validation rejects missing OPENAI_API_KEY or ANTHROPIC_API_KEY."""
    monkeypatch.delenv("APP_ENV", raising=False)
    monkeypatch.delenv("LLM_PROVIDER", raising=False)
    monkeypatch.setenv("OPENAI_API_KEY", "")
    env_oa = tmp_path / ".env.oa"
    env_oa.write_text(
        _base_non_local_env({"APP_ENV": "local", "OPENAI_API_KEY": ""}),
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="OPENAI_API_KEY"):
        Settings(_env_file=str(env_oa))  # type: ignore[call-arg]

    monkeypatch.setenv("ANTHROPIC_API_KEY", "")
    env_ant = tmp_path / ".env.ant"
    env_ant.write_text(
        _base_non_local_env(
            {"APP_ENV": "local", "LLM_PROVIDER": "anthropic", "ANTHROPIC_API_KEY": ""}
        ),
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="ANTHROPIC_API_KEY"):
        Settings(_env_file=str(env_ant))  # type: ignore[call-arg]


@pytest.mark.parametrize(
    ("field_name", "bad_value"),
    [
        ("JWT_SECRET", "change_me_to_a_long_random_secret_at_least_32_chars"),
        ("ADMIN_SEED_PASSWORD", "change_me_admin_password"),
        ("DATA_ENCRYPTION_KEYS", "GENERATE_ME"),
        ("AUDIO_ENCRYPTION_KEY", "GENERATE_ME"),
        ("OPENAI_API_KEY", "sk-openai-replace-me"),
        ("OPENAI_API_KEY", "sk-proj-replace-me"),
    ],
)
def test_startup_guard_rejects_placeholders_outside_local(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    field_name: str,
    bad_value: str,
) -> None:
    """Outside APP_ENV=local, placeholder secrets refuse to start."""
    for var in (
        "APP_ENV",
        "DATABASE_URL",
        "JWT_SECRET",
        "ADMIN_SEED_PASSWORD",
        "DATA_ENCRYPTION_KEYS",
        "AUDIO_ENCRYPTION_KEY",
        "LLM_PROVIDER",
        "LLM_MODEL",
        "OPENAI_API_KEY",
    ):
        monkeypatch.delenv(var, raising=False)

    env_file = tmp_path / ".env"
    env_file.write_text(_base_non_local_env({field_name: bad_value}), encoding="utf-8")

    with pytest.raises(ValueError, match="placeholder"):
        Settings(_env_file=str(env_file))  # type: ignore[call-arg]


def test_startup_guard_rejects_identical_encryption_keys_outside_local(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Outside APP_ENV=local, identical DATA_ENCRYPTION_KEYS and AUDIO_ENCRYPTION_KEY fail."""
    for var in (
        "APP_ENV",
        "DATA_ENCRYPTION_KEYS",
        "AUDIO_ENCRYPTION_KEY",
        "OPENAI_API_KEY",
        "LLM_MODEL",
    ):
        monkeypatch.delenv(var, raising=False)

    env_file = tmp_path / ".env"
    env_file.write_text(
        _base_non_local_env({"DATA_ENCRYPTION_KEYS": _KEY_A, "AUDIO_ENCRYPTION_KEY": _KEY_A}),
        encoding="utf-8",
    )

    with pytest.raises(ValueError, match="must be different keys"):
        Settings(_env_file=str(env_file))  # type: ignore[call-arg]


def test_local_env_allows_placeholder_secrets_when_present(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """APP_ENV=local permits template placeholders for initial scaffolding."""
    for var in (
        "APP_ENV",
        "DATA_ENCRYPTION_KEYS",
        "AUDIO_ENCRYPTION_KEY",
        "OPENAI_API_KEY",
        "LLM_MODEL",
    ):
        monkeypatch.delenv(var, raising=False)

    env_file = tmp_path / ".env"
    env_file.write_text(
        _base_non_local_env(
            {
                "APP_ENV": "local",
                "DATA_ENCRYPTION_KEYS": "GENERATE_ME",
                "AUDIO_ENCRYPTION_KEY": "GENERATE_ME",
                "OPENAI_API_KEY": "sk-openai-replace-me",
                "LLM_MODEL": "set-me",
            }
        ),
        encoding="utf-8",
    )
    settings = Settings(_env_file=str(env_file))  # type: ignore[call-arg]
    assert settings.APP_ENV == "local"


def test_logging_redacts_phones_and_secrets() -> None:
    """Log redaction masks phone numbers and API keys."""
    raw = "Caller +91 9876543210 failed with token sk-ant-secret123456 and AIzaSyTestKey12345"
    redacted = redact_sensitive_text(raw)
    assert "9876543210" not in redacted
    assert "sk-ant-secret123456" not in redacted
    assert "AIzaSyTestKey12345" not in redacted
    assert "[REDACTED_PHONE]" in redacted
    assert "[REDACTED_SECRET]" in redacted


def test_gemini_and_mock_provider_validation(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Gemini requires GEMINI_API_KEY; mock is allowed non-prod and blocked in production."""
    for var in ("APP_ENV", "LLM_PROVIDER", "GEMINI_API_KEY", "OPENAI_API_KEY", "LLM_MODEL"):
        monkeypatch.delenv(var, raising=False)

    missing_gemini = tmp_path / ".env.missing_gemini"
    missing_gemini.write_text(
        _base_non_local_env(
            {
                "LLM_PROVIDER": "gemini",
                "LLM_MODEL": "gemini-2.5-flash",
                "OPENAI_API_KEY": "",
                "GEMINI_API_KEY": "",
            }
        ),
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="GEMINI_API_KEY is required"):
        Settings(_env_file=str(missing_gemini))  # type: ignore[call-arg]

    placeholder_gemini = tmp_path / ".env.placeholder_gemini"
    placeholder_gemini.write_text(
        _base_non_local_env(
            {
                "LLM_PROVIDER": "gemini",
                "LLM_MODEL": "gemini-2.5-flash",
                "GEMINI_API_KEY": "gemini-replace-me",
            }
        ),
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="GEMINI_API_KEY still contains a placeholder"):
        Settings(_env_file=str(placeholder_gemini))  # type: ignore[call-arg]

    mock_local = tmp_path / ".env.mock_local"
    mock_local.write_text(
        _base_non_local_env(
            {
                "APP_ENV": "local",
                "LLM_PROVIDER": "mock",
                "LLM_MODEL": "mock",
                "OPENAI_API_KEY": "",
            }
        ),
        encoding="utf-8",
    )
    loaded_mock = Settings(_env_file=str(mock_local))  # type: ignore[call-arg]
    assert loaded_mock.LLM_PROVIDER == "mock"

    mock_prod = tmp_path / ".env.mock_prod"
    mock_prod.write_text(
        _base_non_local_env(
            {
                "APP_ENV": "production",
                "LLM_PROVIDER": "mock",
                "LLM_MODEL": "mock",
                "OPENAI_API_KEY": "",
            }
        ),
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="LLM_PROVIDER=mock is not allowed"):
        Settings(_env_file=str(mock_prod))  # type: ignore[call-arg]
