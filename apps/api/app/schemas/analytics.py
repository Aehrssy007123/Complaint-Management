"""Pydantic schemas for the operations analytics summary endpoint."""

from __future__ import annotations

from pydantic import BaseModel, Field


class LabelCountItem(BaseModel):
    """Generic label/count pair for chart series."""

    label: str
    count: int = Field(..., ge=0)


class DailyTrendItem(BaseModel):
    """Daily complaint count data point."""

    date: str = Field(..., description="ISO date string (YYYY-MM-DD).")
    count: int = Field(..., ge=0)


class AnalyticsSummaryResponse(BaseModel):
    """Aggregated operational KPIs and chart distributions for GET /api/v1/analytics/summary."""

    total_complaints: int = Field(..., ge=0)
    open_complaints: int = Field(..., ge=0)
    resolved_complaints: int = Field(..., ge=0)
    overdue_complaints: int = Field(..., ge=0)
    needs_review_count: int = Field(..., ge=0)
    avg_resolution_hours: float | None = Field(
        default=None,
        description="Mean hours between created_at and resolved_at for resolved complaints.",
    )
    by_category: list[LabelCountItem]
    by_priority: list[LabelCountItem]
    trend_over_time: list[DailyTrendItem]
    top_products: list[LabelCountItem]
