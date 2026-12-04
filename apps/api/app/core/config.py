"""Centralized application settings loaded from the single root `.env` file.

This is the ONLY module in the backend permitted to read environment variables.
All other modules must consume `Settings` via `get_settings()` or FastAPI DI.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, ValidationError, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


def _resolve_root_env_file() -> Path:
    """Locate the repository root `.env` file when running outside Docker."""
    current = Path(__file__).resolve()
    for parent in current.parents:
        candidate = parent / ".env"
        if candidate.is_file():
            return candidate
    # Fallback to expected monorepo root path (apps/api/app/core/config.py -> root)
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
    DATABASE_URL: str = Field(..., min_length=1)

    # --- Redis ---------------------------------------------------------------
    REDIS_URL: str = Field(..., min_length=1)

    # --- Auth ----------------------------------------------------------------
    JWT_SECRET: str = Field(..., min_length=16)
    JWT_EXPIRE_MINUTES: int = Field(default=480, ge=1)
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
    LLM_PROVIDER: Literal["anthropic", "openai"] = "anthropic"
    LLM_MODEL: str = Field(..., min_length=1)
    ANTHROPIC_API_KEY: str = ""
    OPENAI_API_KEY: str = ""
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
        if self.LLM_PROVIDER == "anthropic" and not self.ANTHROPIC_API_KEY.strip():
            raise ValueError("ANTHROPIC_API_KEY is required when LLM_PROVIDER=anthropic.")
        if self.LLM_PROVIDER == "openai" and not self.OPENAI_API_KEY.strip():
            raise ValueError("OPENAI_API_KEY is required when LLM_PROVIDER=openai.")
        if self.STT_PROVIDER == "openai_whisper" and not self.OPENAI_API_KEY.strip():
            raise ValueError("OPENAI_API_KEY is required when STT_PROVIDER=openai_whisper.")
        if self.STORAGE_BACKEND == "s3" and (
            not self.S3_BUCKET.strip() or not self.S3_REGION.strip()
        ):
            raise ValueError("S3_BUCKET and S3_REGION are required when STORAGE_BACKEND=s3.")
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
        """Enable Secure cookie flag in non-local envs or whenever HTTPS is configured."""
        return self.APP_ENV in {"staging", "production"} or self.API_BASE_URL.startswith(
            "https://"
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
