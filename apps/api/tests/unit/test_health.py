"""Unit tests for the `/api/v1/health` endpoint and security headers."""

from __future__ import annotations

from app.core.config import Settings
from app.main import create_app
from fastapi.testclient import TestClient


def _build_test_settings() -> Settings:
    return Settings(  # type: ignore[call-arg]
        _env_file=None,
        APP_ENV="test",
        WEB_BASE_URL="http://localhost:3000",
        DATABASE_URL="postgresql+psycopg://u:p@localhost:5432/db",
        REDIS_URL="redis://localhost:6379/0",
        JWT_SECRET="test-jwt-secret-at-least-32-chars",
        ADMIN_SEED_EMAIL="admin@shoption.in",
        ADMIN_SEED_PASSWORD="strongpassword123",
        DATA_ENCRYPTION_KEYS="MDEyMzQ1Njc4OWFiY2RlZjAxMjM0NTY3ODlhYmNkZWY=",
        AUDIO_ENCRYPTION_KEY="MDEyMzQ1Njc4OWFiY2RlZjAxMjM0NTY3ODlhYmNkZWY=",
        LLM_PROVIDER="anthropic",
        LLM_MODEL="claude-3-5-sonnet-latest",
        ANTHROPIC_API_KEY="sk-ant-test",
    )


def test_health_endpoint_returns_ok_and_security_headers() -> None:
    """GET /api/v1/health returns status ok and baseline security headers."""
    app = create_app(settings_override=_build_test_settings())
    client = TestClient(app)

    response = client.get("/api/v1/health")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["service"] == "shoption-complaint-api"
    assert body["environment"] == "test"
    assert "timestamp" in body
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert response.headers["X-Frame-Options"] == "DENY"


def test_cors_allows_configured_web_origin_only() -> None:
    """CORS preflight permits WEB_BASE_URL and rejects arbitrary origins."""
    app = create_app(settings_override=_build_test_settings())
    client = TestClient(app)

    allowed = client.options(
        "/api/v1/health",
        headers={
            "Origin": "http://localhost:3000",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert allowed.headers.get("access-control-allow-origin") == "http://localhost:3000"

    disallowed = client.options(
        "/api/v1/health",
        headers={
            "Origin": "https://evil.example.com",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert "access-control-allow-origin" not in disallowed.headers
