"""User repository encapsulating SQLAlchemy queries for `users`."""

from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.user import User


class UserRepository:
    """Data access layer for User entities."""

    def __init__(self, db: Session) -> None:
        self._db = db

    def get_by_email(self, email: str) -> User | None:
        """Fetch a user by normalized lowercase email address."""
        stmt = select(User).where(User.email == email.strip().lower())
        return self._db.scalar(stmt)

    def get_by_id(self, user_id: uuid.UUID) -> User | None:
        """Fetch a user by primary key UUID."""
        stmt = select(User).where(User.id == user_id)
        return self._db.scalar(stmt)

    def create(
        self,
        *,
        email: str,
        password_hash: str,
        full_name: str,
        role: str = "admin",
        is_active: bool = True,
    ) -> User:
        """Persist a new user row and commit the transaction."""
        user = User(
            email=email.strip().lower(),
            password_hash=password_hash,
            full_name=full_name,
            role=role,
            is_active=is_active,
        )
        self._db.add(user)
        self._db.commit()
        self._db.refresh(user)
        return user
