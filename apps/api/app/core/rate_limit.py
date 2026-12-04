"""Redis-backed sliding-window rate limiter for public upload endpoints."""

from __future__ import annotations

import time
import uuid
from abc import ABC, abstractmethod

from fastapi import HTTPException, Request, status
from redis import Redis
from redis.exceptions import RedisError


class RateLimiter(ABC):
    """Abstract rate limiter interface for dependency injection and testing."""

    @abstractmethod
    def check_or_raise(self, key: str) -> None:
        """Record an attempt for `key` and raise HTTP 429 if limit is exceeded."""


class RedisRateLimiter(RateLimiter):
    """Sliding-window rate limiter implemented with a Redis sorted set."""

    def __init__(
        self,
        *,
        redis_url: str,
        limit_per_minute: int,
        burst: int,
        window_seconds: int = 60,
    ) -> None:
        self._redis: Redis = Redis.from_url(redis_url, decode_responses=True)
        self._max_requests = limit_per_minute + burst
        self._window_seconds = window_seconds

    def check_or_raise(self, key: str) -> None:
        """Enforce `limit_per_minute + burst` per 60-second sliding window."""
        now = time.time()
        window_start = now - self._window_seconds
        redis_key = f"rate_limit:upload:{key}"
        member = f"{now}:{uuid.uuid4().hex}"

        try:
            pipe = self._redis.pipeline()
            pipe.zremrangebyscore(redis_key, 0, window_start)
            pipe.zcard(redis_key)
            _, count = pipe.execute()

            if int(count) >= self._max_requests:
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail="Upload rate limit exceeded. Please try again shortly.",
                )

            pipe2 = self._redis.pipeline()
            pipe2.zadd(redis_key, {member: now})
            pipe2.expire(redis_key, self._window_seconds + 5)
            pipe2.execute()
        except HTTPException:
            raise
        except RedisError as exc:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Rate limiter unavailable. Please retry shortly.",
            ) from exc


def extract_client_ip(request: Request) -> str:
    """Resolve caller IP safely from X-Forwarded-For or direct socket peer."""
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()
    if request.client and request.client.host:
        return request.client.host
    return "unknown"
