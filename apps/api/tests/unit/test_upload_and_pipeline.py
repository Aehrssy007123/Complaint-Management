"""Unit tests for audio upload validation, rate limiting, retry, and Phase 3 pipeline."""

from __future__ import annotations

import base64
import os
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from app.adapters.llm.base import LLMAdapter, LLMCompletionResult
from app.adapters.queue.base import QueueAdapter
from app.adapters.storage.local import LocalStorageAdapter
from app.adapters.stt.base import (
    SilentOrUnintelligibleAudioError,
    STTAdapter,
    STTResult,
    TranscriptSegment,
)
from app.core.config import Settings
from app.core.crypto import decrypt_audio_bytes
from app.core.dependencies import (
    get_complaint_service,
    get_current_user,
    get_rate_limiter,
)
from app.core.rate_limit import RateLimiter
from app.main import create_app
from app.models.complaint import Complaint
from app.models.enums import (
    ComplaintCategory,
    ComplaintPriority,
    ComplaintSentiment,
    ComplaintStatus,
    ProcessingState,
)
from app.models.user import User
from app.services.analysis_service import AnalysisService
from app.services.complaint_service import ComplaintService
from app.services.pipeline_service import PipelineService
from fastapi import HTTPException, status
from fastapi.testclient import TestClient


class _MemoryComplaintRepo:
    """In-memory ComplaintRepository double."""

    def __init__(self) -> None:
        self.records: dict[uuid.UUID, Complaint] = {}

    def create_uploaded(
        self,
        *,
        complaint_id: uuid.UUID,
        audio_path: str,
        original_filename: str,
        mime_type: str,
        customer_name: str | None,
        customer_phone: str | None,
    ) -> Complaint:
        now = datetime.now(UTC)
        complaint = Complaint(
            id=complaint_id,
            audio_path=audio_path,
            original_filename=original_filename,
            mime_type=mime_type,
            customer_name=customer_name,
            customer_phone=customer_phone,
            status=ComplaintStatus.PENDING,
            processing_state=ProcessingState.UPLOADED,
            needs_review=False,
            admin_corrected=False,
            created_at=now,
            updated_at=now,
        )
        self.records[complaint_id] = complaint
        return complaint

    def get_by_id(self, complaint_id: uuid.UUID) -> Complaint | None:
        return self.records.get(complaint_id)

    def update_processing_state(
        self,
        complaint: Complaint,
        state: ProcessingState,
        error_message: str | None = None,
    ) -> Complaint:
        complaint.processing_state = state
        complaint.error_message = error_message
        return complaint

    def save_transcription(
        self,
        complaint: Complaint,
        *,
        transcript: str,
        transcript_en: str,
        segments: list[dict[str, Any]],
        language: str,
        stt_model: str,
        next_state: ProcessingState,
    ) -> Complaint:
        complaint.transcript = transcript
        complaint.transcript_en = transcript_en
        complaint.transcript_segments = segments
        complaint.language = language
        complaint.stt_model = stt_model
        complaint.processing_state = next_state
        complaint.error_message = None
        return complaint

    def save_analysis(
        self,
        complaint: Complaint,
        *,
        product: str,
        category: ComplaintCategory,
        summary: str,
        priority: ComplaintPriority,
        priority_reason: str,
        sentiment: ComplaintSentiment,
        confidence: float,
        needs_review: bool,
        ai_original: dict[str, Any],
        suggested_reply: str,
        key_issues: list[str],
        prompt_version: str,
        llm_model: str,
        sla_due_at: datetime,
        embedding: list[float] | None = None,
        next_state: ProcessingState = ProcessingState.DONE,
    ) -> Complaint:
        complaint.product = product
        complaint.category = category
        complaint.summary = summary
        complaint.priority = priority
        complaint.priority_reason = priority_reason
        complaint.sentiment = sentiment
        complaint.confidence = confidence
        complaint.needs_review = needs_review
        complaint.ai_original = ai_original
        complaint.admin_corrected = False
        complaint.suggested_reply = suggested_reply
        complaint.key_issues = key_issues
        complaint.prompt_version = prompt_version
        complaint.llm_model = llm_model
        complaint.sla_due_at = sla_due_at
        if embedding is not None:
            complaint.embedding = embedding
        complaint.processing_state = next_state
        complaint.error_message = None
        return complaint

    def reset_for_retry(self, complaint: Complaint) -> Complaint:
        complaint.processing_state = ProcessingState.UPLOADED
        complaint.error_message = None
        return complaint


class _MemoryQueue(QueueAdapter):
    """Records enqueued job IDs and published SSE state events."""

    def __init__(self) -> None:
        self.enqueued: list[str] = []
        self.events: list[tuple[str, ProcessingState, str | None]] = []

    def enqueue_complaint_pipeline(self, complaint_id: str) -> str:
        self.enqueued.append(complaint_id)
        return f"job-{len(self.enqueued)}"

    def publish_state_event(
        self,
        complaint_id: str,
        state: ProcessingState,
        error_message: str | None = None,
    ) -> None:
        self.events.append((complaint_id, state, error_message))


class _MemoryRateLimiter(RateLimiter):
    def __init__(self, max_calls: int = 5) -> None:
        self.max_calls = max_calls
        self.calls = 0

    def check_or_raise(self, key: str) -> None:
        del key
        self.calls += 1
        if self.calls > self.max_calls:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Rate limit exceeded.",
            )


class _StubSTT(STTAdapter):
    def __init__(self, *, fail_silent: bool = False) -> None:
        self.fail_silent = fail_silent

    def transcribe(self, audio_bytes: bytes, filename: str) -> STTResult:
        del audio_bytes, filename
        if self.fail_silent:
            raise SilentOrUnintelligibleAudioError(
                "Audio recording is silent or contains no intelligible speech."
            )
        return STTResult(
            transcript="मेरा GBRU यूनिट चालू नहीं हो रहा है।",
            transcript_en="My GBRU unit is not turning on.",
            segments=[
                TranscriptSegment(
                    start=0.0,
                    end=2.8,
                    text="मेरा GBRU यूनिट चालू नहीं हो रहा है।",
                )
            ],
            language="Hindi",
            model_name="faster-whisper:small",
        )


class _StubLLM(LLMAdapter):
    def generate_json(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        previous_output: str | None = None,
        validation_error: str | None = None,
    ) -> LLMCompletionResult:
        del system_prompt, user_prompt, previous_output, validation_error
        return LLMCompletionResult(
            raw_text=(
                '{"product":"GBRU Unit","category":"Manufacturing Issue",'
                '"summary":"The customer reports their GBRU unit is not turning on.",'
                '"priority":"High","priority_reason":"Unit is non-functional.",'
                '"sentiment":"Frustrated","confidence":0.91,'
                '"suggested_reply":"हमें खेद है, हमारी तकनीकी टीम आपसे शीघ्र संपर्क करेगी।",'
                '"key_issues":["GBRU unit fails to power on"]}'
            ),
            model_name="anthropic:claude-3-5-sonnet-latest",
        )


def _build_settings(tmp_path: Path) -> Settings:
    key = base64.b64encode(os.urandom(32)).decode("utf-8")
    return Settings(
        _env_file=None,
        APP_ENV="test",
        DATABASE_URL="postgresql+psycopg://u:p@localhost:5432/db",
        REDIS_URL="redis://localhost:6379/0",
        JWT_SECRET="test-jwt-secret-at-least-32-chars-long",
        ADMIN_SEED_EMAIL="admin@shoption.in",
        ADMIN_SEED_PASSWORD="strongpassword123",
        DATA_ENCRYPTION_KEYS="MDEyMzQ1Njc4OWFiY2RlZjAxMjM0NTY3ODlhYmNkZWY=",
        AUDIO_ENCRYPTION_KEY=key,
        LLM_MODEL="claude-3-5-sonnet-latest",
        ANTHROPIC_API_KEY="sk-ant-test",
        STORAGE_PATH=str(tmp_path),
        MAX_UPLOAD_MB=1,
    )


def _make_wav_bytes(payload_size: int = 64) -> bytes:
    return b"RIFF\x24\x00\x00\x00WAVEfmt " + os.urandom(payload_size)


def test_upload_validation_rejects_bad_magic_bytes_empty_and_oversized(tmp_path: Path) -> None:
    """Upload endpoint rejects empty, oversized, and spoofed non-audio files."""
    settings = _build_settings(tmp_path)
    repo = _MemoryComplaintRepo()
    storage = LocalStorageAdapter(str(tmp_path))
    queue = _MemoryQueue()
    service = ComplaintService(
        complaint_repo=repo,  # type: ignore[arg-type]
        storage=storage,
        queue=queue,
        settings=settings,
    )
    app = create_app(settings_override=settings)
    app.dependency_overrides[get_complaint_service] = lambda: service
    app.dependency_overrides[get_rate_limiter] = lambda: _MemoryRateLimiter(max_calls=10)
    client = TestClient(app)

    # Empty file -> 400
    empty_resp = client.post(
        "/api/v1/complaints",
        files={"audio": ("empty.wav", b"", "audio/wav")},
    )
    assert empty_resp.status_code == 400

    # Spoofed HTML pretending to be audio/wav -> 415
    spoof_resp = client.post(
        "/api/v1/complaints",
        files={"audio": ("fake.wav", b"<html><script>alert(1)</script></html>", "audio/wav")},
    )
    assert spoof_resp.status_code == 415

    # Oversized (> 1 MB) -> 413
    too_big = _make_wav_bytes(payload_size=(1024 * 1024) + 100)
    big_resp = client.post(
        "/api/v1/complaints",
        files={"audio": ("big.wav", too_big, "audio/wav")},
    )
    assert big_resp.status_code == 413


def test_upload_encrypts_audio_runs_pipeline_and_supports_retry(tmp_path: Path) -> None:
    """Upload saves AES-GCM encrypted audio, worker transcribes, and retry handles failures."""
    settings = _build_settings(tmp_path)
    repo = _MemoryComplaintRepo()
    storage = LocalStorageAdapter(str(tmp_path))
    queue = _MemoryQueue()
    service = ComplaintService(
        complaint_repo=repo,  # type: ignore[arg-type]
        storage=storage,
        queue=queue,
        settings=settings,
    )
    limiter = _MemoryRateLimiter(max_calls=2)

    app = create_app(settings_override=settings)
    app.dependency_overrides[get_complaint_service] = lambda: service
    app.dependency_overrides[get_rate_limiter] = lambda: limiter
    client = TestClient(app)

    raw_wav = _make_wav_bytes(128)
    resp = client.post(
        "/api/v1/complaints",
        files={"audio": ("farmer_call.wav", raw_wav, "audio/wav")},
        data={"customer_name": "Suresh Patil", "customer_phone": "+919876543210"},
    )
    assert resp.status_code == 202
    body = resp.json()
    assert body["processing_state"] == "uploaded"
    assert body["status"] == "pending"
    assert "audio_path" not in body

    complaint_id = uuid.UUID(body["id"])
    stored_record = repo.get_by_id(complaint_id)
    assert stored_record is not None
    encrypted_on_disk = storage.read(stored_record.audio_path)
    assert encrypted_on_disk != raw_wav
    assert decrypt_audio_bytes(encrypted_on_disk, settings.AUDIO_ENCRYPTION_KEY) == raw_wav
    assert queue.enqueued == [str(complaint_id)]

    # Run failing STT pipeline -> sets failed with safe message
    analysis_service = AnalysisService(llm=_StubLLM(), settings=settings)
    failing_pipeline = PipelineService(
        complaint_repo=repo,  # type: ignore[arg-type]
        storage=storage,
        stt=_StubSTT(fail_silent=True),
        analysis_service=analysis_service,
        queue=queue,
        settings=settings,
    )
    final_failed = failing_pipeline.process_complaint(str(complaint_id))
    assert final_failed == ProcessingState.FAILED
    assert stored_record.processing_state == ProcessingState.FAILED
    assert stored_record.error_message is not None

    # Unauthenticated retry returns 401
    assert client.post(f"/api/v1/complaints/{complaint_id}/retry").status_code == 401

    # Authenticated admin retry resets state and re-enqueues
    admin = User(
        id=uuid.uuid4(),
        email="admin@shoption.in",
        password_hash="x",
        full_name="Admin",
        role="admin",
        is_active=True,
    )
    app.dependency_overrides[get_current_user] = lambda: admin
    retry_resp = client.post(f"/api/v1/complaints/{complaint_id}/retry")
    assert retry_resp.status_code == 202
    assert retry_resp.json()["processing_state"] == "uploaded"

    # Re-run with working STT + LLM -> saves transcript + analysis & moves to done
    ok_pipeline = PipelineService(
        complaint_repo=repo,  # type: ignore[arg-type]
        storage=storage,
        stt=_StubSTT(fail_silent=False),
        analysis_service=analysis_service,
        queue=queue,
        settings=settings,
    )
    final_ok = ok_pipeline.process_complaint(str(complaint_id))
    assert final_ok == ProcessingState.DONE
    assert stored_record.language == "Hindi"
    assert stored_record.transcript_en == "My GBRU unit is not turning on."
    assert stored_record.stt_model == "faster-whisper:small"
    assert stored_record.product == "GBRU"
    assert stored_record.category == ComplaintCategory.MANUFACTURING_ISSUE
    assert stored_record.priority == ComplaintPriority.HIGH
    assert stored_record.needs_review is False
    assert stored_record.prompt_version == "v1"
    assert stored_record.sla_due_at is not None
    assert stored_record.ai_original is not None
    assert len(stored_record.transcript_segments or []) == 1

    # Re-test conflict when complaint is in-flight
    stored_record.processing_state = ProcessingState.ANALYZING
    assert client.post(f"/api/v1/complaints/{complaint_id}/retry").status_code == 409

    # Rate limit triggers 429 on 3rd upload (max_calls=2)
    resp2 = client.post("/api/v1/complaints", files={"audio": ("c2.wav", raw_wav, "audio/wav")})
    assert resp2.status_code == 202
    resp3 = client.post("/api/v1/complaints", files={"audio": ("c3.wav", raw_wav, "audio/wav")})
    assert resp3.status_code == 429
