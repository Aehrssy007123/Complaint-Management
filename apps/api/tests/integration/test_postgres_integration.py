"""PostgreSQL 16 + pgvector integration tests.

Covers encryption, SQL filters, history, vector search, and retry.
"""

from __future__ import annotations

import base64
import os
import uuid
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from app.adapters.embeddings.base import EmbeddingsAdapter
from app.adapters.llm.base import LLMAdapter, LLMCompletionResult
from app.adapters.queue.base import QueueAdapter
from app.adapters.storage.local import LocalStorageAdapter
from app.adapters.stt.base import (
    SilentOrUnintelligibleAudioError,
    STTAdapter,
    STTResult,
    TranscriptSegment,
)
from app.core.config import Settings, get_settings
from app.models.complaint import Complaint
from app.models.enums import (
    ComplaintCategory,
    ComplaintPriority,
    ComplaintSentiment,
    ComplaintStatus,
    ProcessingState,
)
from app.models.user import User
from app.repositories.analytics_repo import AnalyticsRepository
from app.repositories.complaint_repo import ComplaintRepository
from app.repositories.user_repo import UserRepository
from app.schemas.complaint import AnalysisCorrectionRequest, ComplaintSortField
from app.services.analysis_service import AnalysisService
from app.services.complaint_service import ComplaintService
from app.services.pipeline_service import PipelineService
from sqlalchemy import create_engine, text
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session, sessionmaker


def _resolve_postgres_url() -> str:
    try:
        url = get_settings().DATABASE_URL
    except Exception:
        url = ""
    if not url:
        pytest.skip("DATABASE_URL unavailable for Postgres integration tests.")
    return url.replace("@postgres:", "@localhost:")


@pytest.fixture(scope="module")
def pg_session_factory() -> Iterator[sessionmaker[Session]]:
    """Connect to PostgreSQL+pgvector or skip cleanly when unavailable."""
    url = _resolve_postgres_url()
    engine = create_engine(url, connect_args={"connect_timeout": 2}, future=True)
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
    except OperationalError as exc:
        engine.dispose()
        pytest.skip(f"PostgreSQL not reachable for integration tests: {exc}")

    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    yield factory
    engine.dispose()


def _test_settings(tmp_path: Path) -> Settings:
    return Settings(
        _env_file=None,
        APP_ENV="test",
        DATABASE_URL=_resolve_postgres_url(),
        REDIS_URL="redis://localhost:6379/15",
        JWT_SECRET="integration-test-jwt-secret-at-least-32-chars",
        ADMIN_SEED_EMAIL="admin@shoption.in",
        ADMIN_SEED_PASSWORD="strongpassword123",
        DATA_ENCRYPTION_KEYS="MDEyMzQ1Njc4OWFiY2RlZjAxMjM0NTY3ODlhYmNkZWY=",
        AUDIO_ENCRYPTION_KEY=base64.b64encode(os.urandom(32)).decode("utf-8"),
        LLM_PROVIDER="openai",
        LLM_MODEL="gpt-4o-mini",
        OPENAI_API_KEY="sk-openai-integration-test",
        STORAGE_PATH=str(tmp_path),
        DUPLICATE_SIMILARITY_THRESHOLD=0.82,
        DUPLICATE_WINDOW_DAYS=30,
    )


class _MemQueue(QueueAdapter):
    def __init__(self) -> None:
        self.events: list[tuple[str, ProcessingState]] = []

    def enqueue_complaint_pipeline(self, complaint_id: str) -> str:
        return complaint_id

    def publish_state_event(
        self,
        complaint_id: str,
        state: ProcessingState,
        error_message: str | None = None,
    ) -> None:
        del error_message
        self.events.append((complaint_id, state))


class _StubSTT(STTAdapter):
    def __init__(self, *, fail: bool = False) -> None:
        self.fail = fail

    def transcribe(self, audio_bytes: bytes, filename: str) -> STTResult:
        del audio_bytes, filename
        if self.fail:
            raise SilentOrUnintelligibleAudioError("Audio recording is silent.")
        return STTResult(
            transcript="माझ्या GBRU युनिटमध्ये गॅस गळती होत आहे.",
            transcript_en="Gas is leaking from my GBRU unit.",
            segments=[
                TranscriptSegment(
                    start=0.0,
                    end=3.2,
                    text="माझ्या GBRU युनिटमध्ये गॅस गळती होत आहे.",
                )
            ],
            language="Marathi",
            model_name="faster-whisper:small",
        )


class _StubLLM(LLMAdapter):
    def generate_json(self, **kwargs: object) -> LLMCompletionResult:
        del kwargs
        return LLMCompletionResult(
            raw_text=(
                '{"product":"GBRU Unit","category":"Manufacturing Issue",'
                '"summary":"Gas is leaking from the GBRU unit.",'
                '"priority":"High","priority_reason":"Gas leak safety hazard.",'
                '"sentiment":"Angry","confidence":0.94,'
                '"suggested_reply":"आम्ही तात्काळ तंत्रज्ञ पाठवत आहोत.",'
                '"key_issues":["Gas leak"]}'
            ),
            model_name="openai:gpt-4o-mini",
        )


class _StubEmbeddings(EmbeddingsAdapter):
    def __init__(self, vector: list[float]) -> None:
        self._vector = vector

    @property
    def model_name(self) -> str:
        return "paraphrase-multilingual-MiniLM-L12-v2"

    def embed_text(self, text: str) -> list[float]:
        del text
        return self._vector


def test_postgres_encryption_roundtrip_history_filters_and_retry(
    pg_session_factory: sessionmaker[Session],
    tmp_path: Path,
) -> None:
    """Verify EncryptedText ciphertext at rest, status/audit logs, filters, and retry flow."""
    settings = _test_settings(tmp_path)
    storage = LocalStorageAdapter(str(tmp_path))
    queue = _MemQueue()
    created_complaint_ids: list[uuid.UUID] = []
    created_user_id: uuid.UUID | None = None

    with pg_session_factory() as db:
        user_repo = UserRepository(db)
        actor = user_repo.create(
            email=f"integ-{uuid.uuid4().hex[:8]}@shoption.in",
            password_hash="argon2-placeholder",
            full_name="Integration Reviewer",
        )
        created_user_id = actor.id

        repo = ComplaintRepository(db)
        service = ComplaintService(
            complaint_repo=repo,
            storage=storage,
            queue=queue,
            settings=settings,
        )

        try:
            raw_wav = b"RIFF\x24\x00\x00\x00WAVEfmt " + os.urandom(128)
            c1 = service.submit_complaint(
                raw_bytes=raw_wav,
                filename="marathi_call.wav",
                content_type="audio/wav",
                customer_name="प्रमोद देशमुख",
                customer_phone="+919822001122",
            )
            created_complaint_ids.append(c1.id)

            # Fail once on silent audio, then retry and complete full pipeline
            fail_pipe = PipelineService(
                complaint_repo=repo,
                storage=storage,
                stt=_StubSTT(fail=True),
                analysis_service=AnalysisService(llm=_StubLLM(), settings=settings),
                embeddings=_StubEmbeddings([1.0] + [0.0] * 383),
                queue=queue,
                settings=settings,
            )
            assert fail_pipe.process_complaint(str(c1.id)) == ProcessingState.FAILED

            service.retry_complaint(c1.id)
            ok_pipe = PipelineService(
                complaint_repo=repo,
                storage=storage,
                stt=_StubSTT(fail=False),
                analysis_service=AnalysisService(llm=_StubLLM(), settings=settings),
                embeddings=_StubEmbeddings([1.0] + [0.0] * 383),
                queue=queue,
                settings=settings,
            )
            assert ok_pipe.process_complaint(str(c1.id)) == ProcessingState.DONE

            # Verify raw PostgreSQL columns hold Fernet ciphertext, not plaintext PII/transcripts
            raw_row = db.execute(
                text(
                    "SELECT transcript, customer_name, customer_phone "
                    "FROM complaints WHERE id = :id"
                ),
                {"id": c1.id},
            ).one()
            assert raw_row.transcript is not None
            assert "GBRU" not in raw_row.transcript
            assert "प्रमोद" not in raw_row.customer_name
            assert "9822001122" not in raw_row.customer_phone

            # Verify ORM decrypts cleanly
            detail = service.get_complaint_detail(c1.id)
            assert detail.customer_name == "प्रमोद देशमुख"
            assert detail.customer_phone == "+919822001122"
            assert detail.transcript_en == "Gas is leaking from my GBRU unit."
            assert detail.product == "GBRU"

            # Verify status transitions write status_history and resolved_at
            service.update_status(
                c1.id, new_status=ComplaintStatus.IN_PROGRESS, changed_by=actor.id
            )
            service.update_status(
                c1.id, new_status=ComplaintStatus.RESOLVED, changed_by=actor.id
            )
            # Admin correction preserves ai_original and records audit_log
            corrected = service.update_analysis(
                c1.id,
                payload=AnalysisCorrectionRequest(
                    category=ComplaintCategory.ASSEMBLING_ISSUE,
                    priority=ComplaintPriority.MEDIUM,
                ),
                actor_id=actor.id,
            )
            assert corrected.admin_corrected is True
            assert corrected.ai_original is not None
            assert corrected.ai_original["category"] == "Manufacturing Issue"

            history = service.get_history(c1.id)
            assert len(history.status_history) == 3
            assert len(history.audit_log) == 1

            # Verify SQL filtering & sorting
            listed = service.list_complaints(
                product="GBRU",
                category=ComplaintCategory.ASSEMBLING_ISSUE,
                status_filter=ComplaintStatus.RESOLVED,
                sort=ComplaintSortField.PRIORITY_DESC,
            )
            assert any(item.id == c1.id for item in listed.items)

            # Verify analytics SQL query succeeds against real Postgres
            summary = AnalyticsRepository(db).fetch_summary_metrics(trend_days=30)
            assert int(summary["total_complaints"]) >= 1  # type: ignore[arg-type]
        finally:
            for cid in created_complaint_ids:
                obj = db.get(Complaint, cid)
                if obj is not None:
                    db.delete(obj)
            if created_user_id is not None:
                u = db.get(User, created_user_id)
                if u is not None:
                    db.delete(u)
            db.commit()


def test_postgres_pgvector_similarity_search(pg_session_factory: sessionmaker[Session]) -> None:
    """Verify pgvector cosine distance query honors threshold and time window in PostgreSQL."""
    created_ids: list[uuid.UUID] = []
    now = datetime.now(UTC)

    with pg_session_factory() as db:
        repo = ComplaintRepository(db)
        try:
            c1 = Complaint(
                id=uuid.uuid4(),
                audio_path="k1.enc",
                original_filename="k1.wav",
                mime_type="audio/wav",
                product="NOVA",
                category=ComplaintCategory.PRODUCT_BUG,
                priority=ComplaintPriority.MEDIUM,
                sentiment=ComplaintSentiment.FRUSTRATED,
                status=ComplaintStatus.PENDING,
                processing_state=ProcessingState.DONE,
                needs_review=False,
                admin_corrected=False,
                embedding=[1.0, 0.0] + [0.0] * 382,
                created_at=now,
            )
            c2 = Complaint(
                id=uuid.uuid4(),
                audio_path="k2.enc",
                original_filename="k2.wav",
                mime_type="audio/wav",
                product="NOVA",
                category=ComplaintCategory.PRODUCT_BUG,
                priority=ComplaintPriority.MEDIUM,
                sentiment=ComplaintSentiment.FRUSTRATED,
                status=ComplaintStatus.PENDING,
                processing_state=ProcessingState.DONE,
                needs_review=False,
                admin_corrected=False,
                embedding=[0.96, 0.28] + [0.0] * 382,
                created_at=now - timedelta(days=3),
            )
            c3_old = Complaint(
                id=uuid.uuid4(),
                audio_path="k3.enc",
                original_filename="k3.wav",
                mime_type="audio/wav",
                product="NOVA",
                status=ComplaintStatus.PENDING,
                processing_state=ProcessingState.DONE,
                needs_review=False,
                admin_corrected=False,
                embedding=[0.99, 0.14] + [0.0] * 382,
                created_at=now - timedelta(days=45),
            )
            db.add_all([c1, c2, c3_old])
            db.commit()
            created_ids.extend([c1.id, c2.id, c3_old.id])

            matches = repo.find_similar(c1, threshold=0.82, window_days=30, limit=5)
            match_ids = [row.id for row, _ in matches]
            assert c2.id in match_ids
            assert c3_old.id not in match_ids
            assert c1.id not in match_ids
        finally:
            for cid in created_ids:
                obj = db.get(Complaint, cid)
                if obj is not None:
                    db.delete(obj)
            db.commit()
