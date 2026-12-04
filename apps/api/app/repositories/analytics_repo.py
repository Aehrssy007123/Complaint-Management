"""Analytics repository executing aggregation queries against `complaints`."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from sqlalchemy import Date, cast, func, select
from sqlalchemy.orm import Session

from app.models.complaint import Complaint
from app.models.enums import ComplaintStatus


class AnalyticsRepository:
    """SQLAlchemy data access layer for operational analytics metrics."""

    def __init__(self, db: Session) -> None:
        self._db = db

    def fetch_summary_metrics(self, *, trend_days: int = 30) -> dict[str, object]:
        """Compute aggregate counts, resolution time, and group-by distributions."""
        now = datetime.now(UTC)

        total = int(self._db.scalar(select(func.count(Complaint.id))) or 0)
        resolved = int(
            self._db.scalar(
                select(func.count(Complaint.id)).where(
                    Complaint.status == ComplaintStatus.RESOLVED
                )
            )
            or 0
        )
        open_count = total - resolved
        overdue = int(
            self._db.scalar(
                select(func.count(Complaint.id)).where(
                    Complaint.status != ComplaintStatus.RESOLVED,
                    Complaint.sla_due_at.is_not(None),
                    Complaint.sla_due_at < now,
                )
            )
            or 0
        )
        needs_review = int(
            self._db.scalar(
                select(func.count(Complaint.id)).where(Complaint.needs_review.is_(True))
            )
            or 0
        )

        avg_seconds = self._db.scalar(
            select(
                func.avg(
                    func.extract("epoch", Complaint.resolved_at - Complaint.created_at)
                )
            ).where(
                Complaint.status == ComplaintStatus.RESOLVED,
                Complaint.resolved_at.is_not(None),
            )
        )
        avg_hours = (
            round(float(avg_seconds) / 3600.0, 2) if avg_seconds is not None else None
        )

        cat_rows = self._db.execute(
            select(Complaint.category, func.count(Complaint.id))
            .where(Complaint.category.is_not(None))
            .group_by(Complaint.category)
        ).all()
        by_category = [
            (cat.value if cat is not None else "Uncategorized", int(cnt))
            for cat, cnt in cat_rows
        ]

        prio_rows = self._db.execute(
            select(Complaint.priority, func.count(Complaint.id))
            .where(Complaint.priority.is_not(None))
            .group_by(Complaint.priority)
        ).all()
        by_priority = [
            (prio.value if prio is not None else "Unassigned", int(cnt))
            for prio, cnt in prio_rows
        ]

        prod_rows = self._db.execute(
            select(Complaint.product, func.count(Complaint.id))
            .where(Complaint.product.is_not(None))
            .group_by(Complaint.product)
            .order_by(func.count(Complaint.id).desc())
            .limit(10)
        ).all()
        top_products = [(str(prod), int(cnt)) for prod, cnt in prod_rows]

        cutoff = now - timedelta(days=trend_days)
        day_col = cast(Complaint.created_at, Date)
        trend_rows = self._db.execute(
            select(day_col, func.count(Complaint.id))
            .where(Complaint.created_at >= cutoff)
            .group_by(day_col)
            .order_by(day_col.asc())
        ).all()
        trend = [(day.isoformat(), int(cnt)) for day, cnt in trend_rows]

        return {
            "total_complaints": total,
            "open_complaints": open_count,
            "resolved_complaints": resolved,
            "overdue_complaints": overdue,
            "needs_review_count": needs_review,
            "avg_resolution_hours": avg_hours,
            "by_category": by_category,
            "by_priority": by_priority,
            "top_products": top_products,
            "trend_over_time": trend,
        }
