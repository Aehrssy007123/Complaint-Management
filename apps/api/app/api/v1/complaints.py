"""Complaint intake, querying, audio streaming, triage update, and export endpoints."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Annotated

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    Header,
    Query,
    Request,
    Response,
    UploadFile,
    status,
)
from fastapi.responses import StreamingResponse

from app.core.config import Settings, get_settings
from app.core.dependencies import (
    SSEEventSourceFactory,
    enforce_upload_rate_limit,
    get_complaint_service,
    get_current_user,
    get_sse_event_stream_factory,
)
from app.models.enums import ComplaintCategory, ComplaintPriority, ComplaintStatus
from app.models.user import User
from app.schemas.complaint import (
    AnalysisCorrectionRequest,
    ComplaintDetailResponse,
    ComplaintGroupedResponse,
    ComplaintHistoryResponse,
    ComplaintListResponse,
    ComplaintSortField,
    ComplaintUploadResponse,
    SimilarComplaintsResponse,
    StatusUpdateRequest,
)
from app.services.complaint_service import ComplaintService

router = APIRouter(prefix="/complaints", tags=["complaints"])


@router.post(
    "",
    response_model=ComplaintUploadResponse,
    status_code=status.HTTP_202_ACCEPTED,
    dependencies=[Depends(enforce_upload_rate_limit)],
    summary="Upload voice complaint recording",
    description=(
        "Public, rate-limited endpoint that validates audio size and magic bytes, "
        "encrypts audio at rest with AES-256-GCM, stores a complaint record in "
        "`uploaded` state, and queues background transcription and analysis."
    ),
)
async def upload_complaint(
    complaint_service: Annotated[ComplaintService, Depends(get_complaint_service)],
    settings: Annotated[Settings, Depends(get_settings)],
    audio: Annotated[
        UploadFile,
        File(description="Audio recording (wav, mp3, m4a, ogg, webm, flac)."),
    ],
    customer_name: Annotated[str | None, Form(max_length=120)] = None,
    customer_phone: Annotated[str | None, Form(max_length=32)] = None,
) -> ComplaintUploadResponse:
    """Accept an audio upload, encrypt at rest, and return 202 Accepted immediately."""
    raw_bytes = await audio.read(settings.max_upload_bytes + 1)
    complaint = complaint_service.submit_complaint(
        raw_bytes=raw_bytes,
        filename=audio.filename,
        content_type=audio.content_type,
        customer_name=customer_name,
        customer_phone=customer_phone,
    )
    return ComplaintUploadResponse.model_validate(complaint)


@router.get(
    "",
    response_model=ComplaintListResponse,
    summary="List complaints with filters and pagination",
    description=(
        "Returns paginated complaints filtered by priority, category, product, "
        "status, date range, and search query."
    ),
)
def list_complaints(
    complaint_service: Annotated[ComplaintService, Depends(get_complaint_service)],
    _: Annotated[User, Depends(get_current_user)],
    priority: Annotated[ComplaintPriority | None, Query()] = None,
    category: Annotated[ComplaintCategory | None, Query()] = None,
    product: Annotated[str | None, Query(max_length=120)] = None,
    status_filter: Annotated[ComplaintStatus | None, Query(alias="status")] = None,
    date_from: Annotated[datetime | None, Query()] = None,
    date_to: Annotated[datetime | None, Query()] = None,
    q: Annotated[str | None, Query(max_length=200)] = None,
    sort: Annotated[ComplaintSortField, Query()] = ComplaintSortField.CREATED_AT_DESC,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> ComplaintListResponse:
    """List complaints for authenticated operations admins."""
    return complaint_service.list_complaints(
        priority=priority,
        category=category,
        product=product,
        status_filter=status_filter,
        date_from=date_from,
        date_to=date_to,
        q=q,
        sort=sort,
        page=page,
        page_size=page_size,
    )


@router.get(
    "/grouped",
    response_model=ComplaintGroupedResponse,
    summary="List complaints grouped by Product and Category",
    description="Groups matching complaints by Product -> Category sorted descending by count.",
)
def list_grouped_complaints(
    complaint_service: Annotated[ComplaintService, Depends(get_complaint_service)],
    _: Annotated[User, Depends(get_current_user)],
    priority: Annotated[ComplaintPriority | None, Query()] = None,
    category: Annotated[ComplaintCategory | None, Query()] = None,
    product: Annotated[str | None, Query(max_length=120)] = None,
    status_filter: Annotated[ComplaintStatus | None, Query(alias="status")] = None,
    date_from: Annotated[datetime | None, Query()] = None,
    date_to: Annotated[datetime | None, Query()] = None,
    q: Annotated[str | None, Query(max_length=200)] = None,
) -> ComplaintGroupedResponse:
    """Return complaints grouped by product and category for collapsible dashboard view."""
    return complaint_service.get_grouped_complaints(
        priority=priority,
        category=category,
        product=product,
        status_filter=status_filter,
        date_from=date_from,
        date_to=date_to,
        q=q,
    )


@router.get(
    "/export.csv",
    summary="Export filtered complaints as CSV",
    description="Streams an RFC 4180 CSV export of complaints matching the active filters.",
    responses={200: {"content": {"text/csv": {}}}},
)
def export_complaints_csv(
    complaint_service: Annotated[ComplaintService, Depends(get_complaint_service)],
    _: Annotated[User, Depends(get_current_user)],
    priority: Annotated[ComplaintPriority | None, Query()] = None,
    category: Annotated[ComplaintCategory | None, Query()] = None,
    product: Annotated[str | None, Query(max_length=120)] = None,
    status_filter: Annotated[ComplaintStatus | None, Query(alias="status")] = None,
    date_from: Annotated[datetime | None, Query()] = None,
    date_to: Annotated[datetime | None, Query()] = None,
    q: Annotated[str | None, Query(max_length=200)] = None,
) -> Response:
    """Export matching complaint triage metadata as CSV."""
    csv_body = complaint_service.export_csv(
        priority=priority,
        category=category,
        product=product,
        status_filter=status_filter,
        date_from=date_from,
        date_to=date_to,
        q=q,
    )
    return Response(
        content=csv_body,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="complaints-export.csv"'},
    )


@router.get(
    "/stream",
    summary="Live complaint pipeline SSE stream",
    description=(
        "Server-Sent Events stream publishing real-time pipeline state "
        "transitions from Redis pub/sub."
    ),
    responses={200: {"content": {"text/event-stream": {}}}},
)
async def stream_complaint_events(
    request: Request,
    settings: Annotated[Settings, Depends(get_settings)],
    _: Annotated[User, Depends(get_current_user)],
    stream_factory: Annotated[
        SSEEventSourceFactory, Depends(get_sse_event_stream_factory)
    ],
) -> StreamingResponse:
    """Stream complaint processing state transitions over SSE."""
    return StreamingResponse(
        stream_factory(request, settings),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.get(
    "/{complaint_id}",
    response_model=ComplaintDetailResponse,
    summary="Get full complaint detail",
    description="Returns decrypted transcripts, segments, PII, AI metadata, and SLA info.",
)
def get_complaint_detail(
    complaint_id: uuid.UUID,
    complaint_service: Annotated[ComplaintService, Depends(get_complaint_service)],
    _: Annotated[User, Depends(get_current_user)],
) -> ComplaintDetailResponse:
    """Retrieve complete complaint details for an authenticated admin."""
    return complaint_service.get_complaint_detail(complaint_id)


@router.get(
    "/{complaint_id}/audio",
    summary="Stream decrypted complaint audio",
    description=(
        "Decrypts the AES-256-GCM audio recording on demand for authenticated admins, "
        "supporting HTTP Range requests (`206 Partial Content`) for waveform seeking."
    ),
    responses={
        200: {"content": {"audio/*": {}}},
        206: {"content": {"audio/*": {}}},
    },
)
def stream_complaint_audio(
    complaint_id: uuid.UUID,
    complaint_service: Annotated[ComplaintService, Depends(get_complaint_service)],
    _: Annotated[User, Depends(get_current_user)],
    range_header: Annotated[str | None, Header(alias="Range")] = None,
) -> Response:
    """Stream decrypted audio bytes with HTTP Range support."""
    stream = complaint_service.get_decrypted_audio_stream(
        complaint_id,
        range_header=range_header,
    )
    headers = {
        "Accept-Ranges": "bytes",
        "Content-Length": str(len(stream.content)),
        "Cache-Control": "no-store",
    }
    if stream.is_partial:
        headers["Content-Range"] = (
            f"bytes {stream.start}-{stream.end}/{stream.total_size}"
        )
        return Response(
            content=stream.content,
            status_code=status.HTTP_206_PARTIAL_CONTENT,
            media_type=stream.mime_type,
            headers=headers,
        )
    return Response(
        content=stream.content,
        status_code=status.HTTP_200_OK,
        media_type=stream.mime_type,
        headers=headers,
    )


@router.patch(
    "/{complaint_id}/status",
    response_model=ComplaintDetailResponse,
    summary="Update complaint operational status",
    description=(
        "Updates complaint status (`pending`, `in_progress`, `resolved`) "
        "and writes to `status_history`."
    ),
)
def update_complaint_status(
    complaint_id: uuid.UUID,
    payload: StatusUpdateRequest,
    complaint_service: Annotated[ComplaintService, Depends(get_complaint_service)],
    current_user: Annotated[User, Depends(get_current_user)],
) -> ComplaintDetailResponse:
    """Transition complaint status and record history."""
    return complaint_service.update_status(
        complaint_id,
        new_status=payload.status,
        changed_by=current_user.id,
    )


@router.patch(
    "/{complaint_id}/analysis",
    response_model=ComplaintDetailResponse,
    summary="Admin override of AI analysis fields",
    description=(
        "Updates product, category, priority, sentiment, summary, or review flag; "
        "sets `admin_corrected=true`, preserves `ai_original`, and logs to `audit_log`."
    ),
)
def update_complaint_analysis(
    complaint_id: uuid.UUID,
    payload: AnalysisCorrectionRequest,
    complaint_service: Annotated[ComplaintService, Depends(get_complaint_service)],
    current_user: Annotated[User, Depends(get_current_user)],
) -> ComplaintDetailResponse:
    """Apply admin corrections to AI-suggested fields."""
    return complaint_service.update_analysis(
        complaint_id,
        payload=payload,
        actor_id=current_user.id,
    )


@router.get(
    "/{complaint_id}/history",
    response_model=ComplaintHistoryResponse,
    summary="Get complaint status history and admin audit log",
    description="Returns chronological status transitions and admin analysis corrections.",
)
def get_complaint_history(
    complaint_id: uuid.UUID,
    complaint_service: Annotated[ComplaintService, Depends(get_complaint_service)],
    _: Annotated[User, Depends(get_current_user)],
) -> ComplaintHistoryResponse:
    """Return status history and audit log entries."""
    return complaint_service.get_history(complaint_id)


@router.get(
    "/{complaint_id}/similar",
    response_model=SimilarComplaintsResponse,
    summary="Find similar or duplicate complaints",
    description=(
        "Finds complaints within DUPLICATE_WINDOW_DAYS whose summary embeddings "
        "exceed DUPLICATE_SIMILARITY_THRESHOLD via pgvector cosine similarity."
    ),
)
def get_similar_complaints(
    complaint_id: uuid.UUID,
    complaint_service: Annotated[ComplaintService, Depends(get_complaint_service)],
    _: Annotated[User, Depends(get_current_user)],
) -> SimilarComplaintsResponse:
    """Return semantically similar complaints."""
    return complaint_service.get_similar_complaints(complaint_id)


@router.post(
    "/{complaint_id}/retry",
    response_model=ComplaintUploadResponse,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Retry failed complaint processing",
    description="Re-queues a failed complaint for background transcription and analysis.",
)
def retry_complaint(
    complaint_id: uuid.UUID,
    complaint_service: Annotated[ComplaintService, Depends(get_complaint_service)],
    _: Annotated[User, Depends(get_current_user)],
) -> ComplaintUploadResponse:
    """Re-enqueue a failed complaint for processing."""
    complaint = complaint_service.retry_complaint(complaint_id)
    return ComplaintUploadResponse.model_validate(complaint)
