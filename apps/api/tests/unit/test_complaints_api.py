"""Unit tests for Phase 5 complaint list, group, detail, audio Range, updates, and export."""

from __future__ import annotations

import base64
import os
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from app.adapters.queue.base import QueueAdapter
from app.adapters.storage.local import LocalStorageAdapter
from app.core.config import Settings
from app.core.crypto import encrypt_audio_bytes
from app.core.dependencies import get_complaint_service, get_current_user
from app.main import create_app
from app.models.audit_log import AuditLog
from app.models.complaint import Complaint
from app.models.enums import (
    ComplaintCategory,
    ComplaintPriority,
    ComplaintSentiment,
    ComplaintStatus,
    ProcessingState,
)
from app.models.status_history import StatusHistory
from app.models.user import User
from app.schemas.complaint import ComplaintSortField
from app.services.complaint_service import ComplaintService
from fastapi.testclient import TestClient


class _RichMemoryRepo:
    """In-memory ComplaintRepository supporting filtering, sorting, status history, and audit."""

    def __init__(self) -> None:
        self.records: dict[uuid.UUID, Complaint] = {}
        self.status_history: dict[uuid.UUID, list[StatusHistory]] = {}
        self.audit_logs: dict[uuid.UUID, list[AuditLog]] = {}

    def seed(self, complaint: Complaint) -> None:
        self.records[complaint.id] = complaint
        self.status_history.setdefault(
            complaint.id,
            [
                StatusHistory(
                    id=uuid.uuid4(),
                    complaint_id=complaint.id,
                    from_status=None,
                    to_status=complaint.status,
                    changed_by=None,
                    changed_at=complaint.created_at,
                )
            ],
        )
        self.audit_logs.setdefault(complaint.id, [])

    def get_by_id(self, complaint_id: uuid.UUID) -> Complaint | None:
        return self.records.get(complaint_id)

    def _filter(
        self,
        *,
        priority: ComplaintPriority | None = None,
        category: ComplaintCategory | None = None,
        product: str | None = None,
        status: ComplaintStatus | None = None,
        date_from: datetime | None = None,
        date_to: datetime | None = None,
        q: str | None = None,
    ) -> list[Complaint]:
        items = list(self.records.values())
        if priority is not None:
            items = [c for c in items if c.priority == priority]
        if category is not None:
            items = [c for c in items if c.category == category]
        if product is not None and product.strip():
            items = [c for c in items if c.product == product.strip()]
        if status is not None:
            items = [c for c in items if c.status == status]
        if date_from is not None:
            items = [c for c in items if c.created_at >= date_from]
        if date_to is not None:
            items = [c for c in items if c.created_at <= date_to]
        if q is not None and q.strip():
            needle = q.strip().lower()
            items = [
                c
                for c in items
                if needle in (c.summary or "").lower()
                or needle in (c.product or "").lower()
                or needle in (c.priority_reason or "").lower()
            ]
        return items

    def list_complaints(
        self,
        *,
        priority: ComplaintPriority | None = None,
        category: ComplaintCategory | None = None,
        product: str | None = None,
        status: ComplaintStatus | None = None,
        date_from: datetime | None = None,
        date_to: datetime | None = None,
        q: str | None = None,
        sort: ComplaintSortField = ComplaintSortField.CREATED_AT_DESC,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[Complaint], int]:
        filtered = self._filter(
            priority=priority,
            category=category,
            product=product,
            status=status,
            date_from=date_from,
            date_to=date_to,
            q=q,
        )
        rank = {ComplaintPriority.HIGH: 3, ComplaintPriority.MEDIUM: 2, ComplaintPriority.LOW: 1}
        if sort == ComplaintSortField.CREATED_AT_ASC:
            filtered.sort(key=lambda c: c.created_at)
        elif sort == ComplaintSortField.PRIORITY_DESC:
            filtered.sort(
                key=lambda c: (rank.get(c.priority, 0) if c.priority else 0, c.created_at),
                reverse=True,
            )
        else:
            filtered.sort(key=lambda c: c.created_at, reverse=True)

        total = len(filtered)
        start = (page - 1) * page_size
        return filtered[start : start + page_size], total

    def list_filtered_all(self, **kwargs: Any) -> list[Complaint]:
        items = self._filter(**kwargs)
        items.sort(key=lambda c: c.created_at, reverse=True)
        return items

    def update_status(
        self,
        complaint: Complaint,
        *,
        new_status: ComplaintStatus,
        changed_by: uuid.UUID,
    ) -> Complaint:
        old = complaint.status
        if old == new_status:
            return complaint
        complaint.status = new_status
        complaint.resolved_at = (
            datetime.now(UTC) if new_status == ComplaintStatus.RESOLVED else None
        )
        self.status_history[complaint.id].append(
            StatusHistory(
                id=uuid.uuid4(),
                complaint_id=complaint.id,
                from_status=old,
                to_status=new_status,
                changed_by=changed_by,
                changed_at=datetime.now(UTC),
            )
        )
        return complaint

    def apply_admin_correction(
        self,
        complaint: Complaint,
        *,
        updates: dict[str, Any],
        changes: dict[str, dict[str, Any]],
        actor_id: uuid.UUID,
    ) -> Complaint:
        for k, v in updates.items():
            setattr(complaint, k, v)
        complaint.admin_corrected = True
        self.audit_logs[complaint.id].append(
            AuditLog(
                id=uuid.uuid4(),
                complaint_id=complaint.id,
                actor_id=actor_id,
                action="analysis_corrected",
                changes=changes,
                created_at=datetime.now(UTC),
            )
        )
        return complaint

    def get_history(self, complaint_id: uuid.UUID) -> tuple[list[StatusHistory], list[AuditLog]]:
        return self.status_history[complaint_id], self.audit_logs[complaint_id]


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


def _setup_app(tmp_path: Path) -> tuple[TestClient, _RichMemoryRepo, list[uuid.UUID], bytes]:
    key = base64.b64encode(os.urandom(32)).decode("utf-8")
    settings = Settings(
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
    )
    storage = LocalStorageAdapter(str(tmp_path))
    repo = _RichMemoryRepo()

    raw_audio = b"RIFF\x24\x00\x00\x00WAVEfmt " + bytes(range(200))
    c1_id = uuid.uuid4()
    c2_id = uuid.uuid4()
    c3_id = uuid.uuid4()
    enc_path_1 = storage.save(f"complaints/{c1_id}.enc", encrypt_audio_bytes(raw_audio, key))

    now = datetime.now(UTC)
    c1 = Complaint(
        id=c1_id,
        audio_path=enc_path_1,
        original_filename="gbru_leak.wav",
        mime_type="audio/wav",
        transcript="माझ्या GBRU युनिटमधून गॅस गळती होत आहे.",
        transcript_en="Gas is leaking from my GBRU unit.",
        transcript_segments=[{"start": 0.0, "end": 2.5, "text": "Gas is leaking."}],
        language="Marathi",
        customer_name="Ramesh Jadhav",
        customer_phone="+919876543210",
        product="GBRU",
        category=ComplaintCategory.MANUFACTURING_ISSUE,
        summary="=CMD('calc') Gas leak from GBRU unit weld.",
        priority=ComplaintPriority.HIGH,
        priority_reason="Gas leak safety hazard.",
        sentiment=ComplaintSentiment.ANGRY,
        confidence=0.92,
        needs_review=False,
        ai_original={"product": "GBRU", "priority": "High", "category": "Manufacturing Issue"},
        admin_corrected=False,
        suggested_reply="आम्ही तात्काळ तंत्रज्ञ पाठवत आहोत.",
        key_issues=["Gas leak at weld"],
        status=ComplaintStatus.PENDING,
        processing_state=ProcessingState.DONE,
        sla_due_at=now + timedelta(hours=24),
        created_at=now - timedelta(hours=2),
        updated_at=now - timedelta(hours=2),
    )
    c2 = Complaint(
        id=c2_id,
        audio_path=enc_path_1,
        original_filename="nova_invoice.wav",
        mime_type="audio/wav",
        product="NOVA",
        category=ComplaintCategory.INVOICE_ISSUE,
        summary="Wrong GST on NOVA invoice.",
        priority=ComplaintPriority.MEDIUM,
        sentiment=ComplaintSentiment.FRUSTRATED,
        confidence=0.78,
        needs_review=False,
        admin_corrected=False,
        status=ComplaintStatus.IN_PROGRESS,
        processing_state=ProcessingState.DONE,
        sla_due_at=now + timedelta(hours=72),
        created_at=now - timedelta(hours=1),
        updated_at=now - timedelta(hours=1),
    )
    c3 = Complaint(
        id=c3_id,
        audio_path=enc_path_1,
        original_filename="gbru_delivery.wav",
        mime_type="audio/wav",
        product="GBRU",
        category=ComplaintCategory.LATE_DELIVERY,
        summary="GBRU dispatch delayed by 10 days.",
        priority=ComplaintPriority.LOW,
        sentiment=ComplaintSentiment.NEUTRAL,
        confidence=0.81,
        needs_review=False,
        admin_corrected=False,
        status=ComplaintStatus.PENDING,
        processing_state=ProcessingState.DONE,
        sla_due_at=now + timedelta(hours=168),
        created_at=now,
        updated_at=now,
    )
    for item in (c1, c2, c3):
        repo.seed(item)

    service = ComplaintService(
        complaint_repo=repo,  # type: ignore[arg-type]
        storage=storage,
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
    return TestClient(app), repo, [c1_id, c2_id, c3_id], raw_audio


def test_list_filter_group_and_products(tmp_path: Path) -> None:
    """List, filter, grouped view, and products endpoints work and hide audio_path."""
    client, _, _, _ = _setup_app(tmp_path)

    products_resp = client.get("/api/v1/products")
    assert products_resp.status_code == 200
    names = [p["canonical_name"] for p in products_resp.json()["products"]]
    assert "GBRU" in names and "NOVA" in names

    list_resp = client.get("/api/v1/complaints?product=GBRU&sort=priority_desc")
    assert list_resp.status_code == 200
    body = list_resp.json()
    assert body["meta"]["total"] == 2
    assert body["items"][0]["priority"] == "High"
    assert "audio_path" not in body["items"][0]

    grouped_resp = client.get("/api/v1/complaints/grouped")
    assert grouped_resp.status_code == 200
    groups = grouped_resp.json()["groups"]
    assert groups[0]["product"] == "GBRU"
    assert groups[0]["total_count"] == 2
    assert len(groups[0]["categories"]) == 2


def test_detail_audio_range_and_csv_export(tmp_path: Path) -> None:
    """Detail exposes decrypted PII; audio supports 200/206/416; CSV neutralizes formulas."""
    client, _, ids, raw_audio = _setup_app(tmp_path)
    c1_id = ids[0]

    detail = client.get(f"/api/v1/complaints/{c1_id}")
    assert detail.status_code == 200
    djson = detail.json()
    assert djson["customer_name"] == "Ramesh Jadhav"
    assert djson["transcript_en"] == "Gas is leaking from my GBRU unit."
    assert "audio_path" not in djson

    full_audio = client.get(f"/api/v1/complaints/{c1_id}/audio")
    assert full_audio.status_code == 200
    assert full_audio.content == raw_audio
    assert full_audio.headers["accept-ranges"] == "bytes"

    partial = client.get(f"/api/v1/complaints/{c1_id}/audio", headers={"Range": "bytes=10-49"})
    assert partial.status_code == 206
    assert partial.content == raw_audio[10:50]
    assert partial.headers["content-range"] == f"bytes 10-49/{len(raw_audio)}"

    bad_range = client.get(
        f"/api/v1/complaints/{c1_id}/audio",
        headers={"Range": "bytes=9999-99999"},
    )
    assert bad_range.status_code == 416

    csv_resp = client.get("/api/v1/complaints/export.csv?product=GBRU")
    assert csv_resp.status_code == 200
    assert "text/csv" in csv_resp.headers["content-type"]
    assert "'=CMD('calc')" in csv_resp.text


def test_status_history_and_admin_analysis_correction(tmp_path: Path) -> None:
    """Status updates append status_history; analysis overrides preserve ai_original & log diff."""
    client, repo, ids, _ = _setup_app(tmp_path)
    c2_id = ids[1]

    status_resp = client.patch(
        f"/api/v1/complaints/{c2_id}/status",
        json={"status": "resolved"},
    )
    assert status_resp.status_code == 200
    assert status_resp.json()["status"] == "resolved"
    assert status_resp.json()["resolved_at"] is not None

    patch_resp = client.patch(
        f"/api/v1/complaints/{c2_id}/analysis",
        json={"category": "Manufacturing Issue", "priority": "High"},
    )
    assert patch_resp.status_code == 200
    pjson = patch_resp.json()
    assert pjson["admin_corrected"] is True
    assert pjson["category"] == "Manufacturing Issue"
    assert pjson["priority"] == "High"

    history_resp = client.get(f"/api/v1/complaints/{c2_id}/history")
    assert history_resp.status_code == 200
    hjson = history_resp.json()
    assert len(hjson["status_history"]) == 2
    assert hjson["status_history"][-1]["from_status"] == "in_progress"
    assert hjson["status_history"][-1]["to_status"] == "resolved"
    assert len(hjson["audit_log"]) == 1
    assert hjson["audit_log"][0]["action"] == "analysis_corrected"
    assert repo.records[c2_id].admin_corrected is True
