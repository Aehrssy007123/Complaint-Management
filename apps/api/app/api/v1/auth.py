"""Authentication router: login, logout, and current-user inspection."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response, status

from app.core.config import Settings, get_settings
from app.core.dependencies import get_auth_service, get_current_user
from app.core.security import clear_auth_cookie, set_auth_cookie
from app.models.user import User
from app.schemas.auth import AuthMessageResponse, LoginRequest, UserPublic
from app.services.auth_service import AuthService, InvalidCredentialsError

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post(
    "/login",
    response_model=AuthMessageResponse,
    summary="Admin login",
    description=(
        "Authenticates an admin user with email and password and sets an httpOnly JWT cookie."
    ),
)
def login(
    payload: LoginRequest,
    response: Response,
    auth_service: Annotated[AuthService, Depends(get_auth_service)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> AuthMessageResponse:
    """Authenticate user credentials and issue an httpOnly session cookie."""
    try:
        user, token = auth_service.login(payload.email, payload.password)
    except InvalidCredentialsError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(exc),
        ) from exc

    set_auth_cookie(response, token, settings)
    return AuthMessageResponse(
        message="Logged in successfully.",
        user=UserPublic.model_validate(user),
    )


@router.post(
    "/logout",
    response_model=AuthMessageResponse,
    summary="Admin logout",
    description="Clears the httpOnly authentication cookie.",
)
def logout(
    response: Response,
    settings: Annotated[Settings, Depends(get_settings)],
) -> AuthMessageResponse:
    """Invalidate the client session cookie."""
    clear_auth_cookie(response, settings)
    return AuthMessageResponse(message="Logged out successfully.")


@router.get(
    "/me",
    response_model=UserPublic,
    summary="Current authenticated user",
    description="Returns the profile of the currently authenticated admin user.",
)
def get_me(current_user: Annotated[User, Depends(get_current_user)]) -> UserPublic:
    """Return authenticated user profile."""
    return UserPublic.model_validate(current_user)
