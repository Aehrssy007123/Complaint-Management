"""Authentication business logic and admin seeding service."""

from __future__ import annotations

import uuid

from app.core.config import Settings
from app.core.security import create_access_token, hash_password, verify_password
from app.models.user import User
from app.repositories.user_repo import UserRepository


class InvalidCredentialsError(Exception):
    """Raised when login credentials are invalid or the account is inactive."""


class AuthService:
    """Coordinates user credential verification, JWT issuance, and seeding."""

    def __init__(self, user_repo: UserRepository, settings: Settings) -> None:
        self._user_repo = user_repo
        self._settings = settings

    def login(self, email: str, password: str) -> tuple[User, str]:
        """Verify email and Argon2id password, returning (user, access_jwt)."""
        user = self._user_repo.get_by_email(email)
        if user is None or not user.is_active:
            raise InvalidCredentialsError("Invalid email or password.")
        if not verify_password(password, user.password_hash):
            raise InvalidCredentialsError("Invalid email or password.")

        token = create_access_token(
            user_id=str(user.id),
            role=user.role,
            settings=self._settings,
        )
        return user, token

    def get_active_user(self, user_id_raw: str) -> User | None:
        """Look up an active user by UUID string subject."""
        try:
            user_id = uuid.UUID(user_id_raw)
        except ValueError:
            return None
        user = self._user_repo.get_by_id(user_id)
        if user is None or not user.is_active:
            return None
        return user

    def ensure_seed_admin(
        self,
        *,
        email: str,
        password: str,
        full_name: str = "Shoption Operations Admin",
    ) -> tuple[User, bool]:
        """Idempotently create the initial admin user if absent; returns (user, created)."""
        existing = self._user_repo.get_by_email(email)
        if existing is not None:
            return existing, False
        created_user = self._user_repo.create(
            email=email,
            password_hash=hash_password(password),
            full_name=full_name,
            role="admin",
            is_active=True,
        )
        return created_user, True
