"""Analytics service transforming repository aggregations into API schemas."""

from __future__ import annotations

from typing import cast

from app.repositories.analytics_repo import AnalyticsRepository
from app.schemas.analytics import AnalyticsSummaryResponse, DailyTrendItem, LabelCountItem


class AnalyticsService:
    """Coordinates analytics summary generation."""

    def __init__(self, analytics_repo: AnalyticsRepository) -> None:
        self._repo = analytics_repo

    def get_summary(self, *, trend_days: int = 30) -> AnalyticsSummaryResponse:
        """Build operational summary KPIs and distributions."""
        raw = self._repo.fetch_summary_metrics(trend_days=trend_days)
        by_category_raw = cast(list[tuple[str, int]], raw["by_category"])
        by_priority_raw = cast(list[tuple[str, int]], raw["by_priority"])
        top_products_raw = cast(list[tuple[str, int]], raw["top_products"])
        trend_raw = cast(list[tuple[str, int]], raw["trend_over_time"])

        return AnalyticsSummaryResponse(
            total_complaints=cast(int, raw["total_complaints"]),
            open_complaints=cast(int, raw["open_complaints"]),
            resolved_complaints=cast(int, raw["resolved_complaints"]),
            overdue_complaints=cast(int, raw["overdue_complaints"]),
            needs_review_count=cast(int, raw["needs_review_count"]),
            avg_resolution_hours=cast(float | None, raw["avg_resolution_hours"]),
            by_category=[LabelCountItem(label=lbl, count=cnt) for lbl, cnt in by_category_raw],
            by_priority=[LabelCountItem(label=lbl, count=cnt) for lbl, cnt in by_priority_raw],
            top_products=[LabelCountItem(label=lbl, count=cnt) for lbl, cnt in top_products_raw],
            trend_over_time=[DailyTrendItem(date=day, count=cnt) for day, cnt in trend_raw],
        )
