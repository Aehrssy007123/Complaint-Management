# API Reference & Conventions

All endpoints are versioned under `/api/v1`.

## Standard Response Conventions

- **Content-Type:** `application/json` (except decrypted audio streaming `GET /api/v1/complaints/{id}/audio`, SSE `GET /api/v1/complaints/stream`, and CSV export `GET /api/v1/complaints/export.csv`).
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

## Implemented Endpoints (Phase 8)

| Method | Path | Auth | Description |
| --- | --- | --- | --- |
| `GET` | `/api/v1/health` | Public | Service liveness and environment metadata |
| `GET` | `/api/v1/products` | Public | List canonical Shoption products from `catalog/products.yaml` |
| `POST` | `/api/v1/auth/login` | Public | Authenticate admin user and set httpOnly JWT cookie |
| `POST` | `/api/v1/auth/logout` | Public | Clear session cookie |
| `GET` | `/api/v1/auth/me` | Admin Cookie | Return authenticated user profile |
| `POST` | `/api/v1/complaints` | Public (Rate-limited) | Upload audio recording, encrypt at rest, enqueue pipeline (`202`) |
| `GET` | `/api/v1/complaints` | Admin Cookie | Filter, sort, search, and paginate complaints |
| `GET` | `/api/v1/complaints/grouped` | Admin Cookie | Group matching complaints by Product -> Category with counts |
| `GET` | `/api/v1/complaints/stream` | Admin Cookie | Server-Sent Events live stream of pipeline transitions |
| `GET` | `/api/v1/complaints/export.csv` | Admin Cookie | Export matching complaints as RFC 4180 CSV |
| `GET` | `/api/v1/complaints/{id}` | Admin Cookie | Get full complaint detail with decrypted transcript & PII |
| `GET` | `/api/v1/complaints/{id}/audio` | Admin Cookie | Stream decrypted audio with HTTP `Range` (`206`) support |
| `GET` | `/api/v1/complaints/{id}/similar` | Admin Cookie | Find duplicate/similar complaints via `pgvector` cosine distance |
| `PATCH` | `/api/v1/complaints/{id}/status` | Admin Cookie | Update operational status and record `status_history` |
| `PATCH` | `/api/v1/complaints/{id}/analysis` | Admin Cookie | Override AI fields, preserve `ai_original`, write `audit_log` |
| `GET` | `/api/v1/complaints/{id}/history` | Admin Cookie | Get status history and admin correction audit log |
| `POST` | `/api/v1/complaints/{id}/retry` | Admin Cookie | Re-enqueue a failed complaint for processing (`202`) |
| `GET` | `/api/v1/analytics/summary` | Admin Cookie | Aggregated KPIs, category/priority distributions, trends, top products |
