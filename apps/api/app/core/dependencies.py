"""FastAPI dependency providers for repositories, services, adapters, SSE, and auth."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator, Callable
from functools import lru_cache
from typing import Annotated

from fastapi import Cookie, Depends, HTTPException, Request, status
from redis.asyncio import Redis as AsyncRedis
from sqlalchemy.orm import Session

from app.adapters.embeddings import EmbeddingsAdapter, create_embeddings_adapter
from app.adapters.llm import LLMAdapter, create_llm_adapter
from app.adapters.queue import COMPLAINT_EVENTS_CHANNEL, QueueAdapter, create_queue_adapter
from app.adapters.storage import StorageAdapter, create_storage_adapter
from app.adapters.stt import STTAdapter, create_stt_adapter
from app.core.config import Settings, get_settings
from app.core.rate_limit import RateLimiter, RedisRateLimiter, extract_client_ip
from app.core.security import AUTH_COOKIE_NAME, AuthenticationError, decode_access_token
from app.db.session import get_db
from app.models.user import User
from app.repositories.analytics_repo import AnalyticsRepository
from app.repositories.complaint_repo import ComplaintRepository
from app.repositories.user_repo import UserRepository
from app.services.analytics_service import AnalyticsService
from app.services.auth_service import AuthService
from app.services.complaint_service import ComplaintService

SSEEventSourceFactory = Callable[[Request, Settings], AsyncIterator[str]]


@lru_cache(maxsize=1)
def _cached_storage(backend: str, storage_path: str, bucket: str, region: str) -> StorageAdapter:
    del backend, storage_path, bucket, region
    return create_storage_adapter(get_settings())


@lru_cache(maxsize=1)
def _cached_queue(redis_url: str) -> QueueAdapter:
    del redis_url
    return create_queue_adapter(get_settings())


@lru_cache(maxsize=1)
def _cached_stt(provider: str, model: str, compute_type: str) -> STTAdapter:
    del provider, model, compute_type
    return create_stt_adapter(get_settings())


@lru_cache(maxsize=1)
def _cached_llm(provider: str, model: str, timeout_seconds: int) -> LLMAdapter:
    del provider, model, timeout_seconds
    return create_llm_adapter(get_settings())


@lru_cache(maxsize=1)
def _cached_embeddings(model_name: str) -> EmbeddingsAdapter:
    del model_name
    return create_embeddings_adapter(get_settings())


@lru_cache(maxsize=1)
def _cached_rate_limiter(redis_url: str, limit: int, burst: int) -> RateLimiter:
    return RedisRateLimiter(
        redis_url=redis_url,
        limit_per_minute=limit,
        burst=burst,
    )


def get_storage_adapter(
    settings: Annotated[Settings, Depends(get_settings)],
) -> StorageAdapter:
    """Provide the configured storage adapter."""
    return _cached_storage(
        settings.STORAGE_BACKEND,
        settings.STORAGE_PATH,
        settings.S3_BUCKET,
        settings.S3_REGION,
    )


def get_queue_adapter(
    settings: Annotated[Settings, Depends(get_settings)],
) -> QueueAdapter:
    """Provide the configured RQ queue adapter."""
    return _cached_queue(settings.REDIS_URL)


def get_stt_adapter(
    settings: Annotated[Settings, Depends(get_settings)],
) -> STTAdapter:
    """Provide the configured Speech-to-Text adapter."""
    return _cached_stt(
        settings.STT_PROVIDER,
        settings.WHISPER_MODEL,
        settings.WHISPER_COMPUTE_TYPE,
    )


def get_llm_adapter(
    settings: Annotated[Settings, Depends(get_settings)],
) -> LLMAdapter:
    """Provide the configured LLM adapter."""
    return _cached_llm(
        settings.LLM_PROVIDER,
        settings.LLM_MODEL,
        settings.LLM_TIMEOUT_SECONDS,
    )


def get_embeddings_adapter(
    settings: Annotated[Settings, Depends(get_settings)],
) -> EmbeddingsAdapter:
    """Provide the configured local embeddings adapter."""
    return _cached_embeddings(settings.EMBEDDING_MODEL)


def get_rate_limiter(
    settings: Annotated[Settings, Depends(get_settings)],
) -> RateLimiter:
    """Provide the configured upload rate limiter."""
    return _cached_rate_limiter(
        settings.REDIS_URL,
        settings.RATE_LIMIT_UPLOADS_PER_MINUTE,
        settings.RATE_LIMIT_BURST,
    )


def enforce_upload_rate_limit(
    request: Request,
    rate_limiter: Annotated[RateLimiter, Depends(get_rate_limiter)],
) -> None:
    """Apply per-IP upload rate limiting to public complaint submissions."""
    client_ip = extract_client_ip(request)
    rate_limiter.check_or_raise(client_ip)


def get_user_repository(db: Annotated[Session, Depends(get_db)]) -> UserRepository:
    """Provide a request-scoped UserRepository."""
    return UserRepository(db)


def get_complaint_repository(db: Annotated[Session, Depends(get_db)]) -> ComplaintRepository:
    """Provide a request-scoped ComplaintRepository."""
    return ComplaintRepository(db)


def get_analytics_repository(db: Annotated[Session, Depends(get_db)]) -> AnalyticsRepository:
    """Provide a request-scoped AnalyticsRepository."""
    return AnalyticsRepository(db)


def get_auth_service(
    user_repo: Annotated[UserRepository, Depends(get_user_repository)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> AuthService:
    """Provide an AuthService wired with repository and settings."""
    return AuthService(user_repo=user_repo, settings=settings)


def get_complaint_service(
    complaint_repo: Annotated[ComplaintRepository, Depends(get_complaint_repository)],
    storage: Annotated[StorageAdapter, Depends(get_storage_adapter)],
    queue: Annotated[QueueAdapter, Depends(get_queue_adapter)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> ComplaintService:
    """Provide a ComplaintService wired with repository, storage, queue, and settings."""
    return ComplaintService(
        complaint_repo=complaint_repo,
        storage=storage,
        queue=queue,
        settings=settings,
    )


def get_analytics_service(
    analytics_repo: Annotated[AnalyticsRepository, Depends(get_analytics_repository)],
) -> AnalyticsService:
    """Provide an AnalyticsService wired with AnalyticsRepository."""
    return AnalyticsService(analytics_repo=analytics_repo)


async def _redis_sse_stream(request: Request, settings: Settings) -> AsyncIterator[str]:
    """Subscribe to Redis pub/sub channel and yield SSE formatted frames."""
    client: AsyncRedis = AsyncRedis.from_url(settings.REDIS_URL, decode_responses=True)
    pubsub = client.pubsub()
    await pubsub.subscribe(COMPLAINT_EVENTS_CHANNEL)
    yield ": connected\n\n"

    last_keepalive = asyncio.get_running_loop().time()
    try:
        while not await request.is_disconnected():
            message = await pubsub.get_message(ignore_subscribe_messages=True, timeout=1.0)
            if message is not None and message.get("type") == "message":
                data = str(message.get("data", ""))
                yield f"event: complaint_state\ndata: {data}\n\n"
                last_keepalive = asyncio.get_running_loop().time()
            else:
                now = asyncio.get_running_loop().time()
                if now - last_keepalive >= 15.0:
                    yield ": keepalive\n\n"
                    last_keepalive = now
    finally:
        await pubsub.unsubscribe(COMPLAINT_EVENTS_CHANNEL)
        await pubsub.aclose()
        await client.aclose()


def get_sse_event_stream_factory() -> SSEEventSourceFactory:
    """Provide the SSE event generator factory (overridable in tests)."""
    return _redis_sse_stream


def get_current_user(
    auth_service: Annotated[AuthService, Depends(get_auth_service)],
    settings: Annotated[Settings, Depends(get_settings)],
    access_token: Annotated[str | None, Cookie(alias=AUTH_COOKIE_NAME)] = None,
) -> User:
    """Validate the httpOnly JWT cookie and return the active authenticated user."""
    if not access_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required.",
        )

    try:
        payload = decode_access_token(access_token, settings)
    except AuthenticationError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(exc),
        ) from exc

    user = auth_service.get_active_user(payload.user_id)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authenticated user account is unavailable.",
        )
    return user
