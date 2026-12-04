# API Reference & Conventions

All endpoints are versioned under `/api/v1`.

## Standard Response Conventions

- **Content-Type:** `application/json` (except audio streaming `GET /api/v1/complaints/{id}/audio` and SSE `GET /api/v1/complaints/stream` and CSV export `GET /api/v1/complaints/export.csv`).
- **Error Envelope:**
  ```json
  {
    "error": {
      "code": "validation_error",
      "message": "Safe human-readable error description."
    }
  }
  ```
- **Interactive Docs (local dev):**
  - Swagger UI: `/api/v1/docs`
  - ReDoc: `/api/v1/redoc`
  - Machine-readable spec: [`openapi.json`](openapi.json)

## Implemented Endpoints (Phase 1)

| Method | Path | Auth | Description |
| --- | --- | --- | --- |
| `GET` | `/api/v1/health` | Public | Service liveness and environment metadata |
