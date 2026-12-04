"""Analytics summary router."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query

from app.core.dependencies import get_analytics_service, get_current_user
from app.models.user import User
from app.schemas.analytics import AnalyticsSummaryResponse
from app.services.analytics_service import AnalyticsService

router = APIRouter(prefix="/analytics", tags=["analytics"])


@router.get(
    "/summary",
    response_model=AnalyticsSummaryResponse,
    summary="Get complaint analytics summary",
    description=(
        "Returns aggregate counts, SLA overdue volume, average resolution time, "
        "category/priority distributions, top products, and daily complaint trend."
    ),
)
def get_analytics_summary(
    analytics_service: Annotated[AnalyticsService, Depends(get_analytics_service)],
    _: Annotated[User, Depends(get_current_user)],
    trend_days: Annotated[int, Query(ge=7, le=90)] = 30,
) -> AnalyticsSummaryResponse:
    """Return operational analytics for authenticated admins."""
    return analytics_service.get_summary(trend_days=trend_days)
