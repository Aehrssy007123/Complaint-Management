"""Queue adapter factory."""

from __future__ import annotations

from app.adapters.queue.base import QueueAdapter, QueueError
from app.adapters.queue.rq import COMPLAINT_EVENTS_CHANNEL, RQQueueAdapter
from app.core.config import Settings


def create_queue_adapter(settings: Settings) -> QueueAdapter:
    """Instantiate the RQ queue adapter from centralized Settings."""
    return RQQueueAdapter(redis_url=settings.REDIS_URL)


__all__ = [
    "COMPLAINT_EVENTS_CHANNEL",
    "QueueAdapter",
    "QueueError",
    "RQQueueAdapter",
    "create_queue_adapter",
]
