"""Unit tests for Phase 8 embeddings, duplicate detection, SSE stream, and analytics."""

from __future__ import annotations

import math
import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from typing import Any

import numpy as np
import pytest
from app.adapters.embeddings import (
    EmbeddingsError,
    SentenceTransformersEmbeddingsAdapter,
    create_embeddings_adapter,
)
from app.adapters.queue.base import QueueAdapter
from app.adapters.storage.local import LocalStorageAdapter
from app.core.config import Settings
from app.core.dependencies import (
    get_analytics_service,
    get_complaint_service,
    get_current_user,
    get_sse_event_stream_factory,
)
from app.main import create_app
from app.models.complaint import Complaint
from app.models.enums import ComplaintCategory, ComplaintPriority, ComplaintStatus, ProcessingState
from app.models.user import User
from app.services.analytics_service import AnalyticsService
from app.services.complaint_service import ComplaintService
from fastapi import Request
from fastapi.testclient import TestClient


def _cosine_similarity(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    norm_a = math.sqrt(sum(x * x for x in a))
    norm_b = math.sqrt(sum(y * y for y in b))
    if norm_a == 0.0 or norm_b == 0.0:
        return 0.0
    return dot / (norm_a * norm_b)


class _DuplicateMemoryRepo:
    def __init__(self, items: list[Complaint]) -> None:
        self.records = {c.id: c for c in items}

    def get_by_id(self, complaint_id: uuid.UUID) -> Complaint | None:
        return self.records.get(complaint_id)

    def find_similar(
        self,
        complaint: Complaint,
        *,
        threshold: float,
        window_days: int,
        limit: int = 5,
    ) -> list[tuple[Complaint, float]]:
        if complaint.embedding is None:
            return []
        window_start = complaint.created_at - timedelta(days=window_days)
        window_end = complaint.created_at + timedelta(days=window_days)
        scored: list[tuple[Complaint, float]] = []
        for other in self.records.values():
            if other.id == complaint.id or other.embedding is None:
                continue
            if not (window_start <= other.created_at <= window_end):
                continue
            sim = _cosine_similarity(complaint.embedding, other.embedding)
            if sim >= threshold:
                scored.append((other, sim))
        scored.sort(key=lambda pair: pair[1], reverse=True)
        return scored[:limit]


class _FakeAnalyticsRepo:
    def fetch_summary_metrics(self, *, trend_days: int = 30) -> dict[str, object]:
        del trend_days
        return {
            "total_complaints": 12,
            "open_complaints": 5,
            "resolved_complaints": 7,
            "overdue_complaints": 2,
            "needs_review_count": 3,
            "avg_resolution_hours": 18.5,
            "by_category": [("Manufacturing Issue", 5), ("Late Delivery", 4), ("Invoice Issue", 3)],
            "by_priority": [("High", 4), ("Medium", 6), ("Low", 2)],
            "top_products": [("GBRU", 6), ("NOVA", 4), ("IoT Smart Controller", 2)],
            "trend_over_time": [("2026-12-03", 5), ("2026-12-04", 7)],
        }


class _NoopQueue(QueueAdapter):
    def enqueue_complaint_pipeline(self, complaint_id: str) -> str:
        return complaint_id

    def publish_state_event(
        self,
        complaint_id: str,
        state: ProcessingState,
        error_message: str | None = None,
    ) -> None:
        del complaint_id, state, error_message


def _settings() -> Settings:
    return Settings(
        _env_file=None,
        APP_ENV="test",
        DATABASE_URL="postgresql+psycopg://u:p@localhost:5432/db",
        REDIS_URL="redis://localhost:6379/0",
        JWT_SECRET="test-jwt-secret-at-least-32-chars-long",
        ADMIN_SEED_EMAIL="admin@shoption.in",
        ADMIN_SEED_PASSWORD="strongpassword123",
        DATA_ENCRYPTION_KEYS="MDEyMzQ1Njc4OWFiY2RlZjAxMjM0NTY3ODlhYmNkZWY=",
        AUDIO_ENCRYPTION_KEY="MDEyMzQ1Njc4OWFiY2RlZjAxMjM0NTY3ODlhYmNkZWY=",
        LLM_MODEL="claude-3-5-sonnet-latest",
        ANTHROPIC_API_KEY="sk-ant-test",
        DUPLICATE_SIMILARITY_THRESHOLD=0.82,
        DUPLICATE_WINDOW_DAYS=30,
    )


def test_embeddings_adapter_encodes_and_validates() -> None:
    """SentenceTransformersEmbeddingsAdapter produces float vector and rejects empty text."""
    settings = _settings()
    adapter = create_embeddings_adapter(settings)
    assert isinstance(adapter, SentenceTransformersEmbeddingsAdapter)
    assert adapter.model_name == "paraphrase-multilingual-MiniLM-L12-v2"

    class _FakeSTModel:
        def encode(self, text: str, *, normalize_embeddings: bool = True) -> Any:
            assert text == "GBRU leak"
            assert normalize_embeddings is True
            return np.array([0.5] + [0.0] * 383, dtype=np.float32)

    adapter._model = _FakeSTModel()
    vec = adapter.embed_text("GBRU leak")
    assert len(vec) == 384
    assert vec[0] == pytest.approx(0.5)

    with pytest.raises(EmbeddingsError):
        adapter.embed_text("   ")


def test_similar_complaints_respects_threshold_and_window(tmp_path: Any) -> None:
    """Duplicate detection filters by cosine threshold and DUPLICATE_WINDOW_DAYS."""
    now = datetime.now(UTC)
    vec_target = [1.0, 0.0, 0.0]
    vec_close = [0.95, 0.31, 0.0]  # cosine sim ~ 0.95
    vec_far = [0.1, 0.99, 0.0]  # cosine sim ~ 0.10

    c_target = Complaint(
        id=uuid.uuid4(),
        audio_path="a.enc",
        original_filename="a.wav",
        mime_type="audio/wav",
        product="GBRU",
        category=ComplaintCategory.MANUFACTURING_ISSUE,
        priority=ComplaintPriority.HIGH,
        status=ComplaintStatus.PENDING,
        processing_state=ProcessingState.DONE,
        needs_review=False,
        admin_corrected=False,
        embedding=vec_target,
        created_at=now,
        updated_at=now,
    )
    c_match = Complaint(
        id=uuid.uuid4(),
        audio_path="b.enc",
        original_filename="b.wav",
        mime_type="audio/wav",
        product="GBRU",
        category=ComplaintCategory.MANUFACTURING_ISSUE,
        priority=ComplaintPriority.HIGH,
        status=ComplaintStatus.PENDING,
        processing_state=ProcessingState.DONE,
        needs_review=False,
        admin_corrected=False,
        embedding=vec_close,
        created_at=now - timedelta(days=5),
        updated_at=now - timedelta(days=5),
    )
    c_old = Complaint(
        id=uuid.uuid4(),
        audio_path="c.enc",
        original_filename="c.wav",
        mime_type="audio/wav",
        product="GBRU",
        status=ComplaintStatus.PENDING,
        processing_state=ProcessingState.DONE,
        needs_review=False,
        admin_corrected=False,
        embedding=vec_close,
        created_at=now - timedelta(days=60),
        updated_at=now - timedelta(days=60),
    )
    c_dissimilar = Complaint(
        id=uuid.uuid4(),
        audio_path="d.enc",
        original_filename="d.wav",
        mime_type="audio/wav",
        product="NOVA",
        status=ComplaintStatus.PENDING,
        processing_state=ProcessingState.DONE,
        needs_review=False,
        admin_corrected=False,
        embedding=vec_far,
        created_at=now - timedelta(days=1),
        updated_at=now - timedelta(days=1),
    )

    repo = _DuplicateMemoryRepo([c_target, c_match, c_old, c_dissimilar])
    settings = _settings()
    service = ComplaintService(
        complaint_repo=repo,  # type: ignore[arg-type]
        storage=LocalStorageAdapter(str(tmp_path)),
        queue=_NoopQueue(),
        settings=settings,
    )
    admin = User(
        id=uuid.uuid4(),
        email="admin@shoption.in",
        password_hash="x",
        full_name="Admin",
        role="admin",
        is_active=True,
    )

    app = create_app(settings_override=settings)
    app.dependency_overrides[get_complaint_service] = lambda: service
    app.dependency_overrides[get_current_user] = lambda: admin
    client = TestClient(app)

    resp = client.get(f"/api/v1/complaints/{c_target.id}/similar")
    assert resp.status_code == 200
    items = resp.json()["items"]
    assert len(items) == 1
    assert items[0]["id"] == str(c_match.id)
    assert items[0]["similarity_score"] >= 0.82


def test_sse_stream_and_analytics_summary() -> None:
    """SSE stream emits complaint_state events; analytics summary returns KPIs and charts."""
    settings = _settings()
    admin = User(
        id=uuid.uuid4(),
        email="admin@shoption.in",
        password_hash="x",
        full_name="Admin",
        role="admin",
        is_active=True,
    )

    async def _fake_stream(request: Request, _: Settings) -> AsyncIterator[str]:
        del request
        yield ": connected\n\n"
        yield 'event: complaint_state\ndata: {"complaint_id":"123","processing_state":"done"}\n\n'

    app = create_app(settings_override=settings)
    app.dependency_overrides[get_analytics_service] = lambda: AnalyticsService(
        analytics_repo=_FakeAnalyticsRepo()  # type: ignore[arg-type]
    )
    app.dependency_overrides[get_sse_event_stream_factory] = lambda: _fake_stream

    anon_client = TestClient(app)
    assert anon_client.get("/api/v1/analytics/summary").status_code == 401
    assert anon_client.get("/api/v1/complaints/stream").status_code == 401

    app.dependency_overrides[get_current_user] = lambda: admin
    client = TestClient(app)

    sse_resp = client.get("/api/v1/complaints/stream")
    assert sse_resp.status_code == 200
    assert "text/event-stream" in sse_resp.headers["content-type"]
    assert "event: complaint_state" in sse_resp.text

    ana_resp = client.get("/api/v1/analytics/summary")
    assert ana_resp.status_code == 200
    body = ana_resp.json()
    assert body["total_complaints"] == 12
    assert body["overdue_complaints"] == 2
    assert body["avg_resolution_hours"] == 18.5
    assert body["by_category"][0]["label"] == "Manufacturing Issue"
    assert body["top_products"][0]["label"] == "GBRU"
