# Pipeline Failure Handling and Retry

## 1. Purpose

Ensure malformed uploads, transient infrastructure errors, silent/unintelligible audio, unsupported languages, and downstream AI errors fail safely without leaking secrets, file paths, or PII, while enabling admins to retry failed complaints cleanly.

## 2. Inputs

- Invalid HTTP uploads at `POST /api/v1/complaints`
- Exceptions raised inside `PipelineService.process_complaint()` (`STTError`, `StorageError`, `CryptoError`, or unexpected runtime errors)
- Admin retry requests at `POST /api/v1/complaints/{id}/retry`

## 3. Outputs

- Synchronous HTTP errors using standard `ErrorResponse` (`400`, `413`, `415`, `429`, `409`).
- Asynchronous failure persistence: `processing_state = "failed"`, safe `error_message`, and SSE `failed` event on `complaints:events`.

## 4. How It Works

1. **Synchronous Upload Guards:**
   - Streaming size cap reads at most `MAX_UPLOAD_MB + 1` bytes to prevent memory exhaustion (`413`).
   - Magic-byte inspection verifies `RIFF..WAVE`, `ID3`/MPEG sync, `ftyp`, `OggS`, `1A45DFA3`, or `fLaC`, rejecting spoofed HTML/executables (`415`).
   - Sliding-window Redis rate limiter protects public intake (`429`).
2. **Asynchronous Worker Recovery:**
   - Known domain errors (`STTError`, `StorageError`, `CryptoError`) persist their safe message to `complaint.error_message` and transition `processing_state` to `failed`.
   - Unexpected exceptions catch-all logs full stack trace server-side (filtered by `SensitiveDataFilter`) and stores a generic safe message (`"Unexpected error while processing audio recording."`).
3. **Admin Retry (`POST /api/v1/complaints/{id}/retry`):**
   - Rejects in-flight states (`uploaded`, `transcribing`, `analyzing`) with `409 Conflict`.
   - Resets `processing_state` to `uploaded`, clears `error_message`, emits SSE `uploaded`, and re-enqueues the RQ job.

## 5. Configuration (`.env` keys)

| Key | Description |
| --- | --- |
| `MAX_UPLOAD_MB` | Maximum upload payload size |
| `RATE_LIMIT_UPLOADS_PER_MINUTE` | Per-IP upload rate limit |
| `RATE_LIMIT_BURST` | Burst upload allowance |

## 6. Code Location

- Upload validator: `apps/api/app/services/upload_validation.py`
- Rate limiter: `apps/api/app/core/rate_limit.py`
- Pipeline failure handler: `apps/api/app/services/pipeline_service.py`
- Retry service/router: `apps/api/app/services/complaint_service.py`, `apps/api/app/api/v1/complaints.py`

## 7. API Endpoints Involved

- `POST /api/v1/complaints`
- `POST /api/v1/complaints/{id}/retry`

## 8. Example

Failed state event emitted over Redis pub/sub:

```json
{
  "complaint_id": "5b6f3f2c-1c29-4f4c-8d47-9d72b9b5f102",
  "processing_state": "failed",
  "error_message": "Audio recording is silent or contains no intelligible speech.",
  "timestamp": "2026-12-04T17:46:12+00:00"
}
```

## 9. Failure Modes

- Redis outage during public upload returns `503 Service Unavailable` rather than bypassing rate limits.
- Retry on a missing complaint returns `404 Not Found`.

## 10. Tests

- `apps/api/tests/unit/test_upload_and_pipeline.py` (empty/oversized/spoofed upload, rate limit `429`, silent audio failure state, unauthenticated retry `401`, retry `202`, in-flight `409`)

## 11. Version History

| Version | Date | Change |
| --- | --- | --- |
| `v0.1.0` | 2026-12-04 | Initial upload validation, safe worker failure transitions, and retry endpoint |
