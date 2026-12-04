"""Complaint intake, querying, audio streaming, triage updates, and export service."""

from __future__ import annotations

import csv
import io
import math
import uuid
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from fastapi import HTTPException, status

from app.adapters.queue.base import QueueAdapter
from app.adapters.storage.base import StorageAdapter
from app.core.config import Settings
from app.core.crypto import (
    AUDIO_HEADER_SIZE,
    decrypt_audio_range,
    encrypt_audio_bytes,
    parse_audio_header,
)
from app.models.complaint import Complaint
from app.models.enums import ComplaintCategory, ComplaintPriority, ComplaintStatus, ProcessingState
from app.repositories.complaint_repo import ComplaintRepository
from app.schemas.common import PaginationMeta
from app.schemas.complaint import (
    AnalysisCorrectionRequest,
    AuditLogItem,
    ComplaintDetailResponse,
    ComplaintGroupedResponse,
    ComplaintHistoryResponse,
    ComplaintListItem,
    ComplaintListResponse,
    ComplaintSortField,
    GroupedCategoryBucket,
    GroupedProductBucket,
    SimilarComplaintItem,
    SimilarComplaintsResponse,
    StatusHistoryItem,
)
from app.services.analysis_service import compute_sla_due_at
from app.services.product_catalog import ProductCatalog, get_product_catalog
from app.services.upload_validation import validate_audio_upload


@dataclass(frozen=True)
class DecryptedAudioStream:
    """Decrypted audio payload and HTTP response metadata for streaming."""

    content: bytes
    mime_type: str
    total_size: int
    start: int
    end: int
    is_partial: bool


def _sanitize_csv_cell(value: Any) -> str:
    """Neutralize spreadsheet formula-injection prefixes and serialize values safely."""
    if value is None:
        return ""
    text = value.isoformat() if isinstance(value, datetime) else str(value)
    if text and text[0] in ("=", "+", "-", "@"):
        return f"'{text}"
    return text


def parse_http_range(range_header: str, total_size: int) -> tuple[int, int]:
    """Parse an HTTP `Range: bytes=...` header against `total_size`."""
    if total_size <= 0:
        raise HTTPException(
            status_code=status.HTTP_416_REQUESTED_RANGE_NOT_SATISFIABLE,
            detail="Audio stream is empty.",
            headers={"Content-Range": "bytes */0"},
        )

    raw = range_header.strip()
    if not raw.startswith("bytes="):
        raise HTTPException(
            status_code=status.HTTP_416_REQUESTED_RANGE_NOT_SATISFIABLE,
            detail="Unsupported Range unit.",
            headers={"Content-Range": f"bytes */{total_size}"},
        )

    spec = raw.removeprefix("bytes=").split(",")[0].strip()
    if "-" not in spec:
        raise HTTPException(
            status_code=status.HTTP_416_REQUESTED_RANGE_NOT_SATISFIABLE,
            detail="Malformed Range header.",
            headers={"Content-Range": f"bytes */{total_size}"},
        )

    start_part, end_part = spec.split("-", 1)
    try:
        if not start_part and end_part:
            suffix_len = int(end_part)
            if suffix_len <= 0:
                raise ValueError("Invalid suffix length")
            start = max(0, total_size - suffix_len)
            end = total_size - 1
        elif start_part and not end_part:
            start = int(start_part)
            end = total_size - 1
        elif start_part and end_part:
            start = int(start_part)
            end = min(int(end_part), total_size - 1)
        else:
            raise ValueError("Empty range bounds")
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_416_REQUESTED_RANGE_NOT_SATISFIABLE,
            detail="Invalid byte range.",
            headers={"Content-Range": f"bytes */{total_size}"},
        ) from exc

    if start < 0 or start > end or start >= total_size:
        raise HTTPException(
            status_code=status.HTTP_416_REQUESTED_RANGE_NOT_SATISFIABLE,
            detail="Requested range is out of bounds.",
            headers={"Content-Range": f"bytes */{total_size}"},
        )
    return start, end


class ComplaintService:
    """Handles complaint uploads, querying, audio decryption, triage updates, and export."""

    def __init__(
        self,
        *,
        complaint_repo: ComplaintRepository,
        storage: StorageAdapter,
        queue: QueueAdapter,
        settings: Settings,
        catalog: ProductCatalog | None = None,
    ) -> None:
        self._repo = complaint_repo
        self._storage = storage
        self._queue = queue
        self._settings = settings
        self._catalog = catalog or get_product_catalog()

    def _require_complaint(self, complaint_id: uuid.UUID) -> Complaint:
        complaint = self._repo.get_by_id(complaint_id)
        if complaint is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Complaint not found.",
            )
        return complaint

    def submit_complaint(
        self,
        *,
        raw_bytes: bytes,
        filename: str | None,
        content_type: str | None,
        customer_name: str | None,
        customer_phone: str | None,
    ) -> Complaint:
        """Validate, encrypt, store audio, create DB record, and enqueue worker job."""
        validated = validate_audio_upload(
            raw_bytes=raw_bytes,
            filename=filename,
            content_type=content_type,
            max_upload_bytes=self._settings.max_upload_bytes,
        )

        complaint_id = uuid.uuid4()
        storage_key = f"complaints/{complaint_id}.enc"
        encrypted_blob = encrypt_audio_bytes(
            validated.raw_bytes,
            self._settings.AUDIO_ENCRYPTION_KEY,
        )
        saved_key = self._storage.save(storage_key, encrypted_blob)

        clean_name = customer_name.strip() if customer_name and customer_name.strip() else None
        clean_phone = customer_phone.strip() if customer_phone and customer_phone.strip() else None

        complaint = self._repo.create_uploaded(
            complaint_id=complaint_id,
            audio_path=saved_key,
            original_filename=validated.filename,
            mime_type=validated.mime_type,
            customer_name=clean_name,
            customer_phone=clean_phone,
        )
        self._queue.publish_state_event(str(complaint.id), ProcessingState.UPLOADED)
        self._queue.enqueue_complaint_pipeline(str(complaint.id))
        return complaint

    def retry_complaint(self, complaint_id: uuid.UUID) -> Complaint:
        """Re-enqueue a failed or completed complaint for pipeline processing."""
        complaint = self._require_complaint(complaint_id)
        if complaint.processing_state in {
            ProcessingState.UPLOADED,
            ProcessingState.TRANSCRIBING,
            ProcessingState.ANALYZING,
        }:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Complaint is already queued or currently processing.",
            )

        updated = self._repo.reset_for_retry(complaint)
        self._queue.publish_state_event(str(updated.id), ProcessingState.UPLOADED)
        self._queue.enqueue_complaint_pipeline(str(updated.id))
        return updated

    def list_complaints(
        self,
        *,
        priority: ComplaintPriority | None = None,
        category: ComplaintCategory | None = None,
        product: str | None = None,
        status_filter: ComplaintStatus | None = None,
        date_from: datetime | None = None,
        date_to: datetime | None = None,
        q: str | None = None,
        sort: ComplaintSortField = ComplaintSortField.CREATED_AT_DESC,
        page: int = 1,
        page_size: int = 20,
    ) -> ComplaintListResponse:
        """Return filtered, sorted, paginated complaints."""
        rows, total = self._repo.list_complaints(
            priority=priority,
            category=category,
            product=product,
            status=status_filter,
            date_from=date_from,
            date_to=date_to,
            q=q,
            sort=sort,
            page=page,
            page_size=page_size,
        )
        total_pages = math.ceil(total / page_size) if total > 0 else 0
        return ComplaintListResponse(
            items=[ComplaintListItem.model_validate(row) for row in rows],
            meta=PaginationMeta(
                page=page,
                page_size=page_size,
                total=total,
                total_pages=total_pages,
            ),
        )

    def get_grouped_complaints(
        self,
        *,
        priority: ComplaintPriority | None = None,
        category: ComplaintCategory | None = None,
        product: str | None = None,
        status_filter: ComplaintStatus | None = None,
        date_from: datetime | None = None,
        date_to: datetime | None = None,
        q: str | None = None,
    ) -> ComplaintGroupedResponse:
        """Group matching complaints by Product -> Category sorted descending by volume."""
        rows = self._repo.list_filtered_all(
            priority=priority,
            category=category,
            product=product,
            status=status_filter,
            date_from=date_from,
            date_to=date_to,
            q=q,
        )

        by_product: dict[str, dict[str, list[ComplaintListItem]]] = {}
        for row in rows:
            prod_label = row.product or "Unassigned"
            cat_label = row.category.value if row.category else "Uncategorized"
            item = ComplaintListItem.model_validate(row)
            by_product.setdefault(prod_label, {}).setdefault(cat_label, []).append(item)

        product_groups: list[GroupedProductBucket] = []
        for prod_label, cat_map in by_product.items():
            cat_buckets = [
                GroupedCategoryBucket(category=cat, count=len(items), items=items)
                for cat, items in cat_map.items()
            ]
            cat_buckets.sort(key=lambda b: (-b.count, b.category))
            total_count = sum(b.count for b in cat_buckets)
            product_groups.append(
                GroupedProductBucket(
                    product=prod_label,
                    total_count=total_count,
                    categories=cat_buckets,
                )
            )

        product_groups.sort(key=lambda g: (-g.total_count, g.product))
        return ComplaintGroupedResponse(groups=product_groups, total=len(rows))

    def get_complaint_detail(self, complaint_id: uuid.UUID) -> ComplaintDetailResponse:
        """Return full complaint detail with decrypted transcripts and PII."""
        complaint = self._require_complaint(complaint_id)
        return ComplaintDetailResponse.model_validate(complaint)

    def get_decrypted_audio_stream(
        self,
        complaint_id: uuid.UUID,
        *,
        range_header: str | None = None,
    ) -> DecryptedAudioStream:
        """Decrypt the requested plaintext byte range (or full stream) for admin playback."""
        complaint = self._require_complaint(complaint_id)
        header_bytes = self._storage.read_range(complaint.audio_path, 0, AUDIO_HEADER_SIZE)
        header = parse_audio_header(header_bytes)
        total_size = header.plaintext_size

        if range_header:
            start, end = parse_http_range(range_header, total_size)
            is_partial = True
        else:
            start = 0
            end = max(0, total_size - 1)
            is_partial = False

        content = (
            decrypt_audio_range(
                lambda off, length: self._storage.read_range(complaint.audio_path, off, length),
                header,
                start,
                end,
                self._settings.AUDIO_ENCRYPTION_KEY,
            )
            if total_size > 0
            else b""
        )
        return DecryptedAudioStream(
            content=content,
            mime_type=complaint.mime_type,
            total_size=total_size,
            start=start,
            end=end,
            is_partial=is_partial,
        )

    def update_status(
        self,
        complaint_id: uuid.UUID,
        *,
        new_status: ComplaintStatus,
        changed_by: uuid.UUID,
    ) -> ComplaintDetailResponse:
        """Transition operational status and append a status_history record."""
        complaint = self._require_complaint(complaint_id)
        updated = self._repo.update_status(
            complaint,
            new_status=new_status,
            changed_by=changed_by,
        )
        return ComplaintDetailResponse.model_validate(updated)

    def update_analysis(
        self,
        complaint_id: uuid.UUID,
        *,
        payload: AnalysisCorrectionRequest,
        actor_id: uuid.UUID,
    ) -> ComplaintDetailResponse:
        """Apply admin overrides while preserving `ai_original` and logging audit diffs."""
        complaint = self._require_complaint(complaint_id)

        updates: dict[str, Any] = {}
        changes: dict[str, dict[str, Any]] = {}

        if payload.product is not None:
            normalized = self._catalog.normalize(payload.product)
            target_product = (
                normalized if normalized != "Unknown" else payload.product.strip()
            )
            if target_product != complaint.product:
                updates["product"] = target_product
                changes["product"] = {"old": complaint.product, "new": target_product}

        if payload.category is not None and payload.category != complaint.category:
            updates["category"] = payload.category
            changes["category"] = {
                "old": complaint.category.value if complaint.category else None,
                "new": payload.category.value,
            }

        if payload.priority is not None and payload.priority != complaint.priority:
            updates["priority"] = payload.priority
            changes["priority"] = {
                "old": complaint.priority.value if complaint.priority else None,
                "new": payload.priority.value,
            }
            updates["sla_due_at"] = compute_sla_due_at(
                priority=payload.priority,
                settings=self._settings,
                reference_time=complaint.created_at,
            )

        for scalar_field in ("priority_reason", "summary", "needs_review"):
            new_val = getattr(payload, scalar_field)
            old_val = getattr(complaint, scalar_field)
            if new_val is not None and new_val != old_val:
                updates[scalar_field] = new_val
                changes[scalar_field] = {"old": old_val, "new": new_val}

        if payload.sentiment is not None and payload.sentiment != complaint.sentiment:
            updates["sentiment"] = payload.sentiment
            changes["sentiment"] = {
                "old": complaint.sentiment.value if complaint.sentiment else None,
                "new": payload.sentiment.value,
            }

        if not updates:
            return ComplaintDetailResponse.model_validate(complaint)

        updated = self._repo.apply_admin_correction(
            complaint,
            updates=updates,
            changes=changes,
            actor_id=actor_id,
        )
        return ComplaintDetailResponse.model_validate(updated)

    def get_history(self, complaint_id: uuid.UUID) -> ComplaintHistoryResponse:
        """Return status history and admin correction audit log for a complaint."""
        self._require_complaint(complaint_id)
        status_rows, audit_rows = self._repo.get_history(complaint_id)
        return ComplaintHistoryResponse(
            status_history=[StatusHistoryItem.model_validate(r) for r in status_rows],
            audit_log=[AuditLogItem.model_validate(r) for r in audit_rows],
        )

    def get_similar_complaints(self, complaint_id: uuid.UUID) -> SimilarComplaintsResponse:
        """Return similar complaints within DUPLICATE_WINDOW_DAYS above similarity threshold."""
        complaint = self._require_complaint(complaint_id)
        matches = self._repo.find_similar(
            complaint,
            threshold=self._settings.DUPLICATE_SIMILARITY_THRESHOLD,
            window_days=self._settings.DUPLICATE_WINDOW_DAYS,
            limit=5,
        )
        items: list[SimilarComplaintItem] = []
        for match_row, score in matches:
            base_data = ComplaintListItem.model_validate(match_row).model_dump()
            items.append(
                SimilarComplaintItem(
                    **base_data,
                    similarity_score=round(max(0.0, min(1.0, score)), 4),
                )
            )
        return SimilarComplaintsResponse(items=items)

    def export_csv(
        self,
        *,
        priority: ComplaintPriority | None = None,
        category: ComplaintCategory | None = None,
        product: str | None = None,
        status_filter: ComplaintStatus | None = None,
        date_from: datetime | None = None,
        date_to: datetime | None = None,
        q: str | None = None,
    ) -> str:
        """Generate RFC 4180 CSV export of matching operational complaint records."""
        rows = self._repo.list_filtered_all(
            priority=priority,
            category=category,
            product=product,
            status=status_filter,
            date_from=date_from,
            date_to=date_to,
            q=q,
        )

        buffer = io.StringIO()
        writer = csv.writer(buffer)
        writer.writerow(
            [
                "id",
                "created_at",
                "product",
                "category",
                "priority",
                "status",
                "processing_state",
                "language",
                "sentiment",
                "confidence",
                "needs_review",
                "admin_corrected",
                "summary",
                "sla_due_at",
                "resolved_at",
            ]
        )
        for row in rows:
            writer.writerow(
                [
                    _sanitize_csv_cell(row.id),
                    _sanitize_csv_cell(row.created_at),
                    _sanitize_csv_cell(row.product),
                    _sanitize_csv_cell(row.category.value if row.category else ""),
                    _sanitize_csv_cell(row.priority.value if row.priority else ""),
                    _sanitize_csv_cell(row.status.value),
                    _sanitize_csv_cell(row.processing_state.value),
                    _sanitize_csv_cell(row.language),
                    _sanitize_csv_cell(row.sentiment.value if row.sentiment else ""),
                    _sanitize_csv_cell(row.confidence),
                    _sanitize_csv_cell(row.needs_review),
                    _sanitize_csv_cell(row.admin_corrected),
                    _sanitize_csv_cell(row.summary),
                    _sanitize_csv_cell(row.sla_due_at),
                    _sanitize_csv_cell(row.resolved_at),
                ]
            )
        return buffer.getvalue()
