# Asynchronous AI Processing Pipeline

## 1. Purpose

Ingest customer/dealer voice recordings via `POST /api/v1/complaints`, return `202 Accepted` immediately without blocking the HTTP request thread, and execute transcription, structured LLM extraction, SLA computation, and duplicate detection asynchronously in an RQ worker while publishing real-time SSE state updates.

## 2. Inputs

- Audio upload (`multipart/form-data`): `audio` file (`wav`, `mp3`, `m4a`, `ogg`, `webm`, `flac`), optional `customer_name`, optional `customer_phone`.
- Complaint UUID queued on Redis queue `complaints`.

## 3. Outputs

- Encrypted audio stored via `StorageAdapter` (`complaints/<uuid>.enc`).
- Encrypted `transcript`, encrypted `transcript_en`, `transcript_segments` JSONB, `language`, and `stt_model`.
- Real-time JSON events published to Redis pub/sub channel `complaints:events` at every state transition (`uploaded` -> `transcribing` -> `analyzing` -> `done` or `failed`).

## 4. How It Works

```mermaid
sequenceDiagram
    participant C as Client / Farmer
    participant API as FastAPI API
    participant ST as StorageAdapter (AES-256-GCM)
    participant DB as PostgreSQL
    participant RQ as Redis / RQ Worker
    participant STT as STTAdapter (faster_whisper)
    participant LLM as LLMAdapter (OpenAI / Anthropic / Gemini / Mock)

    C->>API: POST /api/v1/complaints
    API->>API: Rate limit + size + MIME + magic-byte check
    API->>ST: Save AES-256-GCM encrypted audio
    API->>DB: Insert Complaint (processing_state=uploaded)
    API->>RQ: Publish SSE 'uploaded' & enqueue job
    API-->>C: 202 Accepted {id, processing_state: uploaded}
    RQ->>DB: Update state -> transcribing
    RQ->>RQ: Publish SSE 'transcribing'
    RQ->>ST: Read & decrypt audio bytes in memory
    RQ->>STT: Transcribe + translate locally
    RQ->>DB: Save encrypted transcripts, segments, language, state -> analyzing
    RQ->>RQ: Publish SSE 'analyzing'
    RQ->>LLM: Analyze English transcript (optional phone redaction)
    RQ->>DB: Normalize product, compute SLA, embed summary (384d), state -> done
    RQ->>RQ: Publish SSE 'done'
```

## 5. Configuration (`.env` keys)

| Key | Description |
| --- | --- |
| `REDIS_URL` | Redis broker URL for RQ jobs and pub/sub events |
| `STORAGE_BACKEND` | `local` or `s3` |
| `STORAGE_PATH` | Local directory for encrypted audio blobs |
| `MAX_UPLOAD_MB` | Maximum upload file size in MB |
| `AUDIO_ENCRYPTION_KEY` | 32-byte base64 key for AES-256-GCM audio encryption |
| `RATE_LIMIT_UPLOADS_PER_MINUTE` | Sliding-window public upload limit per IP |
| `RATE_LIMIT_BURST` | Burst allowance above per-minute rate |
| `LLM_PROVIDER` | Primary LLM adapter (`openai` default \| `anthropic` \| `gemini` \| `mock`) |
| `LLM_TIMEOUT_SECONDS` | LLM API request timeout in seconds (`60`) |

## 6. Code Location

- Router: `apps/api/app/api/v1/complaints.py`
- Intake & Retry Service: `apps/api/app/services/complaint_service.py`
- Upload Validation: `apps/api/app/services/upload_validation.py`
- Pipeline Service: `apps/api/app/services/pipeline_service.py`
- Queue Adapter: `apps/api/app/adapters/queue/{base.py,rq.py}`
- Worker Entrypoint: `apps/api/app/workers/{runner.py,tasks.py}`

## 7. API Endpoints Involved

- `POST /api/v1/complaints` (public, rate-limited, returns `202 Accepted`)
- `POST /api/v1/complaints/{id}/retry` (admin-authenticated, returns `202 Accepted`)

## 8. Example

`POST /api/v1/complaints` response (`202 Accepted`):

```json
{
  "id": "5b6f3f2c-1c29-4f4c-8d47-9d72b9b5f102",
  "processing_state": "uploaded",
  "status": "pending",
  "created_at": "2026-12-04T17:45:00Z"
}
```

## 9. Failure Modes

- Empty file (`400`), oversized file (`413`), invalid magic bytes / MIME mismatch (`415`), rate limit exceeded (`429`), Redis unavailable (`503`).
- Any worker exception sets `processing_state=failed`, stores a safe non-PII `error_message`, and emits an SSE `failed` event.

## 10. Tests

- `apps/api/tests/unit/test_upload_and_pipeline.py`
- `apps/api/tests/unit/test_storage.py`

## 11. Version History

| Version | Date | Change |
| --- | --- | --- |
| `v0.1.0` | 2026-12-04 | Initial upload, AES-GCM encrypted storage, RQ worker, and pipeline up to transcript |
