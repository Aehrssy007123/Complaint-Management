"""Authentication request and response schemas."""

from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class LoginRequest(BaseModel):
    """Admin login credentials payload."""

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "email": "admin@shoption.in",
                "password": "change_me_admin_password",
            }
        }
    )

    email: str = Field(..., min_length=3, max_length=255, description="Admin account email.")
    password: str = Field(..., min_length=1, max_length=256, description="Plaintext password.")


class UserPublic(BaseModel):
    """Publicly safe representation of an authenticated user."""

    model_config = ConfigDict(
        from_attributes=True,
        json_schema_extra={
            "example": {
                "id": "b6d9f9f6-2f44-4d62-a2a0-484d06d07e11",
                "email": "admin@shoption.in",
                "full_name": "Shoption Admin",
                "role": "admin",
                "is_active": True,
                "created_at": "2026-12-04T17:30:00Z",
            }
        },
    )

    id: uuid.UUID
    email: str
    full_name: str
    role: str
    is_active: bool
    created_at: datetime


class AuthMessageResponse(BaseModel):
    """Simple confirmation payload for login/logout actions."""

    message: str
    user: UserPublic | None = None
