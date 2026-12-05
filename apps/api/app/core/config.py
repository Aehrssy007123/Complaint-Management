"""Centralized application settings loaded from the single root `.env` file.

This is the ONLY module in the backend permitted to read environment variables.
All other modules must consume `Settings` via `get_settings()` or FastAPI DI.
"""

from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, ValidationError, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_PLACEHOLDER_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"change_me", re.IGNORECASE),
    re.compile(r"replace-me", re.IGNORECASE),
    re.compile(r"sk-.*replace-me", re.IGNORECASE),
    re.compile(r"GENERATE_ME", re.IGNORECASE),
)


def _contains_placeholder_secret(value: str) -> bool:
    return any(pattern.search(value) for pattern in _PLACEHOLDER_PATTERNS)


def _resolve_root_env_file() -> Path:
    """Locate the repository root `.env` file when running outside Docker."""
    current = Path(__file__).resolve()
    for parent in current.parents:
        candidate = parent / ".env"
        if candidate.is_file():
            return candidate
    if len(current.parents) > 4:
        return current.parents[4] / ".env"
    return Path(".env")


ROOT_ENV_FILE = _resolve_root_env_file()


class ConfigurationError(RuntimeError):
    """Raised at startup when required configuration is missing or invalid."""


class Settings(BaseSettings):
    """Application settings validated at startup using Pydantic v2."""

    model_config = SettingsConfigDict(
        env_file=str(ROOT_ENV_FILE),
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore",
    )

    # --- App -----------------------------------------------------------------
    APP_ENV: Literal["local", "staging", "production", "test"] = "local"
    API_BASE_URL: str = "http://localhost:8000"
    WEB_BASE_URL: str = "http://localhost:3000"
    NEXT_PUBLIC_API_URL: str = "http://localhost:8000/api/v1"
    LOG_LEVEL: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"

    # --- Database ------------------------------------------------------------
    POSTGRES_USER: str = "shoption"
    POSTGRES_PASSWORD: str = ""
    POSTGRES_DB: str = "complaints"
    DATABASE_URL: str = Field(..., min_length=1)

    # --- Redis ---------------------------------------------------------------
    REDIS_URL: str = Field(..., min_length=1)

    # --- Auth ----------------------------------------------------------------
    JWT_SECRET: str = Field(..., min_length=16)
    JWT_EXPIRE_MINUTES: int = Field(default=480, ge=1)
    COOKIE_SECURE: bool = False
    ADMIN_SEED_EMAIL: str = Field(..., min_length=3)
    ADMIN_SEED_PASSWORD: str = Field(..., min_length=8)

    # --- Encryption ----------------------------------------------------------
    DATA_ENCRYPTION_KEYS: str = Field(..., min_length=1)
    AUDIO_ENCRYPTION_KEY: str = Field(..., min_length=1)

    # --- AI: Speech-to-Text --------------------------------------------------
    STT_PROVIDER: Literal["faster_whisper", "openai_whisper"] = "faster_whisper"
    WHISPER_MODEL: str = Field(default="small", min_length=1)
    WHISPER_COMPUTE_TYPE: str = Field(default="int8", min_length=1)

    # --- AI: LLM Analysis ----------------------------------------------------
    LLM_PROVIDER: Literal["openai", "anthropic", "gemini", "mock"] = "openai"
    LLM_MODEL: str = Field(..., min_length=1)
    LLM_TIMEOUT_SECONDS: int = Field(default=60, ge=1)
    OPENAI_API_KEY: str = ""
    ANTHROPIC_API_KEY: str = ""
    GEMINI_API_KEY: str = ""
    PROMPT_VERSION: str = Field(default="v1", min_length=1)
    CONFIDENCE_THRESHOLD: float = Field(default=0.6, ge=0.0, le=1.0)
    REDACT_PII_BEFORE_LLM: bool = True

    # --- AI: Embeddings & Duplicate Detection --------------------------------
    EMBEDDING_MODEL: str = Field(
        default="paraphrase-multilingual-MiniLM-L12-v2",
        min_length=1,
    )
    DUPLICATE_SIMILARITY_THRESHOLD: float = Field(default=0.82, ge=0.0, le=1.0)
    DUPLICATE_WINDOW_DAYS: int = Field(default=30, ge=1)

    # --- Storage -------------------------------------------------------------
    STORAGE_BACKEND: Literal["local", "s3"] = "local"
    STORAGE_PATH: str = Field(default="./storage/audio", min_length=1)
    MAX_UPLOAD_MB: int = Field(default=25, ge=1)
    S3_BUCKET: str = ""
    S3_REGION: str = ""
    S3_ENDPOINT_URL: str = ""
    S3_ACCESS_KEY_ID: str = ""
    S3_SECRET_ACCESS_KEY: str = ""

    # --- SLA -----------------------------------------------------------------
    SLA_HIGH_HOURS: int = Field(default=24, ge=1)
    SLA_MEDIUM_HOURS: int = Field(default=72, ge=1)
    SLA_LOW_HOURS: int = Field(default=168, ge=1)

    # --- Rate Limiting -------------------------------------------------------
    RATE_LIMIT_UPLOADS_PER_MINUTE: int = Field(default=10, ge=1)
    RATE_LIMIT_BURST: int = Field(default=5, ge=0)

    @model_validator(mode="after")
    def validate_provider_requirements(self) -> Settings:
        """Fail fast if credentials required by selected providers are missing."""
        if self.LLM_PROVIDER == "mock" and self.APP_ENV == "production":
            raise ValueError("LLM_PROVIDER=mock is not allowed when APP_ENV=production.")
        if self.LLM_PROVIDER == "openai" and not self.OPENAI_API_KEY.strip():
            raise ValueError("OPENAI_API_KEY is required when LLM_PROVIDER=openai.")
        if self.LLM_PROVIDER == "anthropic" and not self.ANTHROPIC_API_KEY.strip():
            raise ValueError("ANTHROPIC_API_KEY is required when LLM_PROVIDER=anthropic.")
        if self.LLM_PROVIDER == "gemini" and not self.GEMINI_API_KEY.strip():
            raise ValueError("GEMINI_API_KEY is required when LLM_PROVIDER=gemini.")
        if self.STT_PROVIDER == "openai_whisper" and not self.OPENAI_API_KEY.strip():
            raise ValueError("OPENAI_API_KEY is required when STT_PROVIDER=openai_whisper.")
        if self.STORAGE_BACKEND == "s3" and (
            not self.S3_BUCKET.strip() or not self.S3_REGION.strip()
        ):
            raise ValueError("S3_BUCKET and S3_REGION are required when STORAGE_BACKEND=s3.")
        return self

    @model_validator(mode="after")
    def validate_production_secrets(self) -> Settings:
        """Outside APP_ENV=local, reject placeholder secrets and identical encryption keys."""
        if self.APP_ENV == "local":
            return self

        if self.LLM_MODEL.strip().lower() == "set-me":
            raise ValueError("LLM_MODEL cannot remain 'set-me' outside APP_ENV=local.")

        secret_fields: list[tuple[str, str]] = [
            ("DATABASE_URL", self.DATABASE_URL),
            ("JWT_SECRET", self.JWT_SECRET),
            ("ADMIN_SEED_PASSWORD", self.ADMIN_SEED_PASSWORD),
            ("DATA_ENCRYPTION_KEYS", self.DATA_ENCRYPTION_KEYS),
            ("AUDIO_ENCRYPTION_KEY", self.AUDIO_ENCRYPTION_KEY),
        ]
        if self.POSTGRES_PASSWORD.strip():
            secret_fields.append(("POSTGRES_PASSWORD", self.POSTGRES_PASSWORD))
        if self.LLM_PROVIDER == "openai" or self.STT_PROVIDER == "openai_whisper":
            secret_fields.append(("OPENAI_API_KEY", self.OPENAI_API_KEY))
        if self.LLM_PROVIDER == "anthropic":
            secret_fields.append(("ANTHROPIC_API_KEY", self.ANTHROPIC_API_KEY))
        if self.LLM_PROVIDER == "gemini":
            secret_fields.append(("GEMINI_API_KEY", self.GEMINI_API_KEY))
        if self.STORAGE_BACKEND == "s3":
            secret_fields.extend(
                [
                    ("S3_ACCESS_KEY_ID", self.S3_ACCESS_KEY_ID),
                    ("S3_SECRET_ACCESS_KEY", self.S3_SECRET_ACCESS_KEY),
                ]
            )

        for field_name, field_value in secret_fields:
            if _contains_placeholder_secret(field_value):
                raise ValueError(
                    f"{field_name} still contains a placeholder value outside APP_ENV=local."
                )

        audio_key = self.AUDIO_ENCRYPTION_KEY.strip()
        if any(db_key == audio_key for db_key in self.data_encryption_key_list):
            raise ValueError(
                "DATA_ENCRYPTION_KEYS and AUDIO_ENCRYPTION_KEY must be different keys "
                "outside APP_ENV=local."
            )

        return self

    @property
    def data_encryption_key_list(self) -> list[str]:
        """Return ordered Fernet keys for MultiFernet (first encrypts, all decrypt)."""
        return [k.strip() for k in self.DATA_ENCRYPTION_KEYS.split(",") if k.strip()]

    @property
    def max_upload_bytes(self) -> int:
        """Return the maximum upload size in bytes."""
        return self.MAX_UPLOAD_MB * 1024 * 1024

    @property
    def cookie_secure(self) -> bool:
        """Enable Secure cookie flag when configured or in staging/production/HTTPS."""
        return (
            self.COOKIE_SECURE
            or self.APP_ENV in {"staging", "production"}
            or self.API_BASE_URL.startswith("https://")
        )


def format_validation_error(exc: ValidationError) -> str:
    """Format Pydantic validation errors into an actionable startup message."""
    lines = ["Invalid or missing environment configuration (check root .env):"]
    for err in exc.errors():
        loc = ".".join(str(part) for part in err.get("loc", ())) or "settings"
        msg = err.get("msg", "invalid value")
        lines.append(f"  - {loc}: {msg}")
    return "\n".join(lines)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Load and cache validated settings, failing fast with a clear error message."""
    try:
        return Settings()
    except ValidationError as exc:
        raise ConfigurationError(format_validation_error(exc)) from exc
