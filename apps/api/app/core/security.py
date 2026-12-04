"""Password hashing (Argon2id) and JWT session cookie helpers."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import jwt
from argon2 import PasswordHasher, Type
from argon2.exceptions import VerifyMismatchError
from fastapi import Response

from app.core.config import Settings

AUTH_COOKIE_NAME = "shoption_access_token"
JWT_ALGORITHM = "HS256"

_password_hasher = PasswordHasher(type=Type.ID)


class AuthenticationError(ValueError):
    """Raised when a JWT token is missing, expired, or invalid."""


@dataclass(frozen=True)
class TokenPayload:
    """Decoded claims extracted from a verified access token."""

    user_id: str
    role: str
    exp: datetime


def hash_password(plain_password: str) -> str:
    """Hash a plaintext password using Argon2id."""
    return _password_hasher.hash(plain_password)


def verify_password(plain_password: str, password_hash: str) -> bool:
    """Verify a plaintext password against a stored Argon2id hash."""
    try:
        return _password_hasher.verify(password_hash, plain_password)
    except VerifyMismatchError:
        return False


def create_access_token(user_id: str, role: str, settings: Settings) -> str:
    """Create a signed HS256 JWT containing user subject, role, and expiration."""
    now = datetime.now(UTC)
    expire_at = now + timedelta(minutes=settings.JWT_EXPIRE_MINUTES)
    payload = {
        "sub": user_id,
        "role": role,
        "type": "access",
        "iat": int(now.timestamp()),
        "exp": int(expire_at.timestamp()),
    }
    return jwt.encode(payload, settings.JWT_SECRET, algorithm=JWT_ALGORITHM)


def decode_access_token(token: str, settings: Settings) -> TokenPayload:
    """Verify and decode an access JWT."""
    try:
        claims = jwt.decode(token, settings.JWT_SECRET, algorithms=[JWT_ALGORITHM])
    except jwt.PyJWTError as exc:
        raise AuthenticationError("Invalid or expired authentication token.") from exc

    if claims.get("type") != "access" or not isinstance(claims.get("sub"), str):
        raise AuthenticationError("Malformed authentication token claims.")

    exp_ts = claims.get("exp")
    if not isinstance(exp_ts, (int, float)):
        raise AuthenticationError("Authentication token missing expiration.")

    return TokenPayload(
        user_id=claims["sub"],
        role=str(claims.get("role", "admin")),
        exp=datetime.fromtimestamp(exp_ts, tz=UTC),
    )


def set_auth_cookie(response: Response, token: str, settings: Settings) -> None:
    """Attach the signed JWT to an httpOnly, SameSite=Strict cookie."""
    response.set_cookie(
        key=AUTH_COOKIE_NAME,
        value=token,
        max_age=settings.JWT_EXPIRE_MINUTES * 60,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="strict",
        path="/",
    )


def clear_auth_cookie(response: Response, settings: Settings) -> None:
    """Clear the authentication cookie on logout."""
    response.delete_cookie(
        key=AUTH_COOKIE_NAME,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="strict",
        path="/",
    )
