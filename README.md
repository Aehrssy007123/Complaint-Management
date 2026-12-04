# Shoption AI-Powered Complaint Management Portal

Internal voice complaint intake, transcription, structured analysis, and resolution tracking portal built for **Shoption** ([shoption.in](https://shoption.in)) farmers, dealers, and operations teams across India (English, Hindi, Marathi, and Hinglish).

## Overview

Customers or field representatives upload audio/call recordings of complaints. The platform transcribes speech locally on the server, analyzes the English/translated transcript with a structured LLM pipeline, normalizes the product against `catalog/products.yaml`, detects potential repeat complaints using local multilingual embeddings in `pgvector`, and surfaces everything in a calm, operations-focused admin dashboard.

## Architecture

```mermaid
flowchart LR
    U[Farmer / Dealer] -->|Audio Upload| W[Next.js Web App]
    A[Admin Ops] -->|Dashboard & Review| W
    W -->|/api/v1 HTTP + SSE| API[FastAPI Backend]
    API -->|Encrypted Audio| ST[(Local / S3 Storage)]
    API -->|Metadata & Encrypted PII| DB[(PostgreSQL 16 + pgvector)]
    API -->|Enqueue Job| Q[(Redis + RQ)]
    Q --> WK[RQ Worker]
    WK -->|Local STT| FW[faster-whisper]
    WK -->|Transcript Text Only| LLM[OpenAI / Anthropic Adapter]
    WK -->|384d Embeddings| EMB[sentence-transformers]
    WK -->|State Events| Q
    Q -->|Pub/Sub SSE| API
```

## Key Features (Roadmap)

- **Privacy-first local audio processing:** AES-256-GCM audio encryption at rest; local `faster-whisper` transcription so raw audio never leaves the server; MultiFernet DB column encryption for transcripts and customer PII.
- **Multilingual intake:** Auto-detects English, Hindi, Marathi, and Hinglish with timestamped segments and English translation.
- **Structured classification & SLA tracking:** Product normalization (`catalog/products.yaml`), 5-category taxonomy, priority rules, confidence threshold flagging (`needs_review`), and SLA due dates.
- **Human-in-the-loop review:** Side-by-side waveform player, click-to-seek transcript, admin overrides with audit trail (`ai_original` preserved), and suggested replies in the customer's language.
- **Duplicate detection & analytics:** Local `paraphrase-multilingual-MiniLM-L12-v2` embeddings in `pgvector`, live SSE progress updates, CSV export, and operations analytics.

## Quick Start (Docker Compose)

1. Copy the root environment template and fill in secrets:
   ```bash
   cp .env.example .env
   ```
2. Start all services (`postgres`, `redis`, `api`, `worker`, `web`):
   ```bash
   docker compose up -d --build
   ```
3. Verify the API health check:
   ```bash
   curl http://localhost:8000/api/v1/health
   ```

## Environment Variables

All services read from the single root `.env` file. See [docs/guides/environment.md](docs/guides/environment.md) (generated from [.env.example](.env.example)) for every key and default.

## API Overview

All backend routes are versioned under `/api/v1`.
- OpenAPI specification: [docs/api/openapi.json](docs/api/openapi.json)
- API conventions: [docs/api/README.md](docs/api/README.md)

## Testing & Quality

```bash
make lint       # ruff (API) + eslint (Web)
make typecheck  # mypy (API) + tsc (Web)
make test       # pytest (API) + next build (Web)
```

## Screenshots

_Dashboard and detail view screenshots will be added in Phase 9 under `docs/screenshots/`._

## Documentation

Full architecture, ADRs, AI feature specifications, and guides live in [docs/README.md](docs/README.md).
