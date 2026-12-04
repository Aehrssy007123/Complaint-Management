"""Unit tests for Argon2id password hashing, JWT cookies, auth endpoints, and admin seed."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from app.core.config import Settings
from app.core.dependencies import get_auth_service
from app.core.security import AUTH_COOKIE_NAME, hash_password, verify_password
from app.main import create_app
from app.models.user import User
from app.services.auth_service import AuthService
from fastapi.testclient import TestClient


class FakeUserRepository:
    """In-memory UserRepository double for fast auth unit tests."""

    def __init__(self) -> None:
        self._users: dict[str, User] = {}

    def get_by_email(self, email: str) -> User | None:
        return self._users.get(email.strip().lower())

    def get_by_id(self, user_id: uuid.UUID) -> User | None:
        for user in self._users.values():
            if user.id == user_id:
                return user
        return None

    def create(
        self,
        *,
        email: str,
        password_hash: str,
        full_name: str,
        role: str = "admin",
        is_active: bool = True,
    ) -> User:
        normalized = email.strip().lower()
        user = User(
            id=uuid.uuid4(),
            email=normalized,
            password_hash=password_hash,
            full_name=full_name,
            role=role,
            is_active=is_active,
            created_at=datetime.now(UTC),
            updated_at=datetime.now(UTC),
        )
        self._users[normalized] = user
        return user


def _build_settings(app_env: str = "test") -> Settings:
    return Settings(
        _env_file=None,
        APP_ENV=app_env,
        API_BASE_URL="https://api.shoption.in" if app_env == "production" else "http://localhost:8000",
        WEB_BASE_URL="http://localhost:3000",
        DATABASE_URL="postgresql+psycopg://u:p@localhost:5432/db",
        REDIS_URL="redis://localhost:6379/0",
        JWT_SECRET="test-jwt-secret-at-least-32-chars-long",
        JWT_EXPIRE_MINUTES=60,
        ADMIN_SEED_EMAIL="admin@shoption.in",
        ADMIN_SEED_PASSWORD="strongpassword123",
        DATA_ENCRYPTION_KEYS="MDEyMzQ1Njc4OWFiY2RlZjAxMjM0NTY3ODlhYmNkZWY=",
        AUDIO_ENCRYPTION_KEY="MDEyMzQ1Njc4OWFiY2RlZjAxMjM0NTY3ODlhYmNkZWY=",
        LLM_PROVIDER="anthropic",
        LLM_MODEL="claude-3-5-sonnet-latest",
        ANTHROPIC_API_KEY="sk-ant-test",
    )


def test_argon2id_password_hash_and_verify() -> None:
    """Passwords use Argon2id and reject incorrect candidates."""
    hashed = hash_password("Shoption@2026")
    assert hashed.startswith("$argon2id$")
    assert verify_password("Shoption@2026", hashed) is True
    assert verify_password("wrong-password", hashed) is False


def test_auth_login_me_and_logout_flow() -> None:
    """Login issues httpOnly SameSite=Strict cookie; /me requires it; logout clears it."""
    settings = _build_settings()
    fake_repo = FakeUserRepository()
    auth_service = AuthService(user_repo=fake_repo, settings=settings)  # type: ignore[arg-type]
    _, created = auth_service.ensure_seed_admin(
        email="admin@shoption.in",
        password="strongpassword123",
    )
    assert created is True

    # Verify idempotent re-seed
    _, created_again = auth_service.ensure_seed_admin(
        email="admin@shoption.in",
        password="strongpassword123",
    )
    assert created_again is False

    app = create_app(settings_override=settings)
    app.dependency_overrides[get_auth_service] = lambda: auth_service
    client = TestClient(app)

    # Unauthenticated /me fails with 401
    assert client.get("/api/v1/auth/me").status_code == 401

    # Wrong password fails with 401
    bad_login = client.post(
        "/api/v1/auth/login",
        json={"email": "admin@shoption.in", "password": "wrong"},
    )
    assert bad_login.status_code == 401

    # Valid login sets httpOnly SameSite=strict cookie
    login_resp = client.post(
        "/api/v1/auth/login",
        json={"email": "admin@shoption.in", "password": "strongpassword123"},
    )
    assert login_resp.status_code == 200
    assert login_resp.json()["user"]["email"] == "admin@shoption.in"
    assert "password_hash" not in login_resp.json()["user"]
    set_cookie_header = login_resp.headers.get("set-cookie", "").lower()
    assert AUTH_COOKIE_NAME in set_cookie_header
    assert "httponly" in set_cookie_header
    assert "samesite=strict" in set_cookie_header

    # Authenticated /me returns current user
    me_resp = client.get("/api/v1/auth/me")
    assert me_resp.status_code == 200
    assert me_resp.json()["email"] == "admin@shoption.in"

    # Logout clears cookie and subsequent /me returns 401
    logout_resp = client.post("/api/v1/auth/logout")
    assert logout_resp.status_code == 200
    assert client.get("/api/v1/auth/me").status_code == 401


def test_production_login_sets_secure_cookie_flag() -> None:
    """Production environment enforces Secure flag on the auth cookie."""
    settings = _build_settings(app_env="production")
    fake_repo = FakeUserRepository()
    auth_service = AuthService(user_repo=fake_repo, settings=settings)  # type: ignore[arg-type]
    auth_service.ensure_seed_admin(
        email="admin@shoption.in",
        password="strongpassword123",
    )

    app = create_app(settings_override=settings)
    app.dependency_overrides[get_auth_service] = lambda: auth_service
    client = TestClient(app)

    login_resp = client.post(
        "/api/v1/auth/login",
        json={"email": "admin@shoption.in", "password": "strongpassword123"},
    )
    assert login_resp.status_code == 200
    set_cookie_header = login_resp.headers.get("set-cookie", "").lower()
    assert "secure" in set_cookie_header
