"""Health check endpoint for liveness and readiness verification."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends

from app.core.config import Settings, get_settings
from app.schemas.common import HealthResponse

router = APIRouter(tags=["health"])


@router.get(
    "/health",
    response_model=HealthResponse,
    summary="Health check",
    description="Returns service liveness metadata, active environment, and UTC timestamp.",
)
def get_health(
    settings: Annotated[Settings, Depends(get_settings)],
) -> HealthResponse:
    """Return service health metadata without touching external secrets."""
    return HealthResponse(
        status="ok",
        service="shoption-complaint-api",
        version="0.1.0",
        environment=settings.APP_ENV,
        timestamp=datetime.now(UTC),
    )
