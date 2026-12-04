"""Idempotent script to seed the initial admin user from root `.env` settings."""

from __future__ import annotations

from app.core.config import get_settings
from app.db.session import get_session_factory
from app.repositories.user_repo import UserRepository
from app.services.auth_service import AuthService


def seed_admin() -> bool:
    """Create the configured admin account if it does not already exist."""
    settings = get_settings()
    session_factory = get_session_factory()
    with session_factory() as db:
        repo = UserRepository(db)
        service = AuthService(user_repo=repo, settings=settings)
        _, created = service.ensure_seed_admin(
            email=settings.ADMIN_SEED_EMAIL,
            password=settings.ADMIN_SEED_PASSWORD,
        )
        return created


if __name__ == "__main__":
    was_created = seed_admin()
    if was_created:
        print("Created initial admin user.")
    else:
        print("Initial admin user already exists; skipping.")
