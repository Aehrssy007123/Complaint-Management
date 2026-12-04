"""Redis + RQ background job queue and Redis pub/sub event adapter."""

from __future__ import annotations

import json
from datetime import UTC, datetime

from redis import Redis
from redis.exceptions import RedisError
from rq import Queue

from app.adapters.queue.base import QueueAdapter, QueueError
from app.models.enums import ProcessingState

COMPLAINT_EVENTS_CHANNEL = "complaints:events"
COMPLAINT_TASK_PATH = "app.workers.tasks.process_complaint_job"


class RQQueueAdapter(QueueAdapter):
    """Queues complaint jobs in RQ and broadcasts SSE state events over Redis pub/sub."""

    def __init__(self, redis_url: str, queue_name: str = "complaints") -> None:
        self._redis = Redis.from_url(redis_url, decode_responses=True)
        # RQ stores pickled job payloads, so binary decode_responses=False connection is used.
        self._rq_redis = Redis.from_url(redis_url, decode_responses=False)
        self._queue = Queue(name=queue_name, connection=self._rq_redis)

    @property
    def redis_client(self) -> Redis:
        """Expose the Redis text client for rate limiting and pub/sub."""
        return self._redis

    def enqueue_complaint_pipeline(self, complaint_id: str) -> str:
        """Enqueue `process_complaint_job` for `complaint_id` with a 10-minute job timeout."""
        try:
            job = self._queue.enqueue(
                COMPLAINT_TASK_PATH,
                complaint_id,
                job_timeout=600,
            )
            return str(job.id)
        except RedisError as exc:
            raise QueueError("Failed to enqueue complaint processing job.") from exc

    def publish_state_event(
        self,
        complaint_id: str,
        state: ProcessingState,
        error_message: str | None = None,
    ) -> None:
        """Publish a JSON state transition event onto the Redis pub/sub channel."""
        payload = json.dumps(
            {
                "complaint_id": complaint_id,
                "processing_state": state.value,
                "error_message": error_message,
                "timestamp": datetime.now(UTC).isoformat(),
            }
        )
        try:
            self._redis.publish(COMPLAINT_EVENTS_CHANNEL, payload)
        except RedisError as exc:
            raise QueueError("Failed to publish complaint state event.") from exc
