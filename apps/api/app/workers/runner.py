"""RQ worker process entrypoint listening on the `complaints` queue."""

from __future__ import annotations

import logging

from redis import Redis
from rq import Worker

from app.core.config import get_settings
from app.core.logging import configure_logging

logger = logging.getLogger(__name__)


def main() -> None:
    """Start the RQ worker connected to REDIS_URL."""
    settings = get_settings()
    configure_logging(settings.LOG_LEVEL)
    redis_conn = Redis.from_url(settings.REDIS_URL, decode_responses=False)
    logger.info("Starting RQ worker listening on queue 'complaints'...")
    worker = Worker(["complaints"], connection=redis_conn)
    worker.work(with_scheduler=False)


if __name__ == "__main__":
    main()
