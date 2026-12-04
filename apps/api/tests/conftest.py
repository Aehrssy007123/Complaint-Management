"""Shared pytest configuration and test fixtures."""

from __future__ import annotations

import os
from pathlib import Path

_TEST_DB_FERNET_KEY = "MDEyMzQ1Njc4OWFiY2RlZjAxMjM0NTY3ODlhYmNkZWY="
_TEST_AUDIO_AES_KEY = "ZmVkY2JhOTg3NjU0MzIxMGZlZGNiYTk4NzY1NDMyMTA="


def _seed_test_environment() -> None:
    """Ensure required settings exist for unit tests even when root `.env` is absent."""
    defaults = {
        "APP_ENV": "test",
        "API_BASE_URL": "http://localhost:8000",
        "WEB_BASE_URL": "http://localhost:3000",
        "NEXT_PUBLIC_API_URL": "http://localhost:8000/api/v1",
        "POSTGRES_USER": "shoption",
        "POSTGRES_PASSWORD": "test_db_password_value",
        "POSTGRES_DB": "complaints_test",
        "DATABASE_URL": "postgresql+psycopg://shoption:testpass@localhost:5432/complaints_test",
        "REDIS_URL": "redis://localhost:6379/15",
        "JWT_SECRET": "test-jwt-secret-must-be-at-least-32-characters-long",
        "JWT_EXPIRE_MINUTES": "60",
        "COOKIE_SECURE": "false",
        "ADMIN_SEED_EMAIL": "admin@shoption.in",
        "ADMIN_SEED_PASSWORD": "test_admin_password",
        "DATA_ENCRYPTION_KEYS": _TEST_DB_FERNET_KEY,
        "AUDIO_ENCRYPTION_KEY": _TEST_AUDIO_AES_KEY,
        "STT_PROVIDER": "faster_whisper",
        "WHISPER_MODEL": "tiny",
        "WHISPER_COMPUTE_TYPE": "int8",
        "LLM_PROVIDER": "openai",
        "LLM_MODEL": "gpt-4o-mini",
        "LLM_TIMEOUT_SECONDS": "60",
        "OPENAI_API_KEY": "sk-openai-test-key",
        "ANTHROPIC_API_KEY": "",
        "PROMPT_VERSION": "v1",
        "CONFIDENCE_THRESHOLD": "0.6",
        "EMBEDDING_MODEL": "paraphrase-multilingual-MiniLM-L12-v2",
        "DUPLICATE_SIMILARITY_THRESHOLD": "0.82",
        "DUPLICATE_WINDOW_DAYS": "30",
        "STORAGE_BACKEND": "local",
        "STORAGE_PATH": "./storage/test_audio",
        "MAX_UPLOAD_MB": "25",
        "SLA_HIGH_HOURS": "24",
        "SLA_MEDIUM_HOURS": "72",
        "SLA_LOW_HOURS": "168",
        "RATE_LIMIT_UPLOADS_PER_MINUTE": "10",
        "RATE_LIMIT_BURST": "5",
    }
    repo_root = Path(__file__).resolve().parents[3]
    if not (repo_root / ".env").is_file():
        for key, value in defaults.items():
            os.environ.setdefault(key, value)


_seed_test_environment()
