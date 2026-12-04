# Shoption AI-Powered Complaint Management Portal

Internal voice complaint intake, transcription, structured analysis, and resolution tracking portal built for **Shoption** ([shoption.in](https://shoption.in)) farmers, dealers, and operations teams across India (English, Hindi, Marathi, and Hinglish).

## Overview

Customers or field representatives upload audio/call recordings of complaints. The platform transcribes speech locally on the server, analyzes the English/translated transcript with a structured LLM pipeline (OpenAI default via adapter pattern, Anthropic optional), normalizes the product against `catalog/products.yaml`, detects potential repeat complaints using local multilingual embeddings in `pgvector`, and surfaces everything in a calm, operations-focused admin dashboard.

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

## Key Features

- **Privacy-first local audio processing:** AES-256-GCM seekable chunked audio encryption at rest; local `faster-whisper` transcription so raw audio never leaves the server; MultiFernet DB column encryption for transcripts and customer PII; startup validation blocking placeholder secrets outside local dev.
- **Multilingual intake:** Auto-detects English, Hindi, Marathi, and Hinglish with timestamped segments and local English translation.
- **Structured classification & SLA tracking:** Deterministic `ProductCatalog` normalization (`catalog/products.yaml`), 5-category taxonomy, priority rules, confidence threshold flagging (`needs_review`), and SLA due dates with live overdue indicators.
- **Human-in-the-loop review:** Authenticated waveform player (`wavesurfer.js` over HTTP `Range` requests), click-to-seek transcript, original vs. English translation toggle, admin overrides with audit trail (`ai_original` preserved), and copyable suggested replies in the customer's language.
- **Duplicate detection, live updates & analytics:** Local `paraphrase-multilingual-MiniLM-L12-v2` 384-d embeddings in `pgvector`, Redis pub/sub SSE updates, Recharts analytics dashboard, and UTF-8 CSV export.

## Quick Start (Docker Compose)

1. Copy the root environment template and fill in fresh secrets and your `OPENAI_API_KEY` / `LLM_MODEL`:
   ```bash
   cp .env.example .env
   ```
2. Start infrastructure (`postgres`, `redis`) or the full stack (`api`, `worker`, `web`):
   ```bash
   make up
   ```
3. Run database migrations, seed the admin user, and optionally load 25 sample multilingual complaints inside the `api` container:
   ```bash
   make migrate      # docker compose run --rm api alembic upgrade head
   make seed-admin   # docker compose run --rm api python scripts/seed_admin.py
   make seed         # docker compose run --rm api python scripts/seed.py
   ```
4. Verify the API health check and configured LLM key:
   ```bash
   curl http://localhost:8000/api/v1/health
   make check-llm    # docker compose run --rm api python scripts/check_llm.py
   ```

## Environment Variables

All services read from the single root `.env` file. See [docs/guides/environment.md](docs/guides/environment.md) (generated from [.env.example](.env.example)) for every key and default.

## API Overview

All backend routes are versioned under `/api/v1`.
- OpenAPI specification: [docs/api/openapi.json](docs/api/openapi.json)
- API conventions: [docs/api/README.md](docs/api/README.md)

## Testing, Evaluation & Quality

```bash
make lint        # ruff check . (API) + next lint (Web)
make typecheck   # mypy app (API) + tsc --noEmit (Web)
make test        # pytest (API unit + postgres integration) + next build (Web)
make evaluate    # STT WER, catalog normalization, and live LLM eval -> docs/ai/evaluation.md
```

Run Playwright E2E tests against running API and Web servers:

```bash
cd apps/web
npm run test:e2e
```

## Screenshots

### Public Audio Upload (`/`)
![Public voice complaint upload page](docs/screenshots/upload.png)

### Admin Complaints Table (`/complaints`)
![Admin complaints table view](docs/screenshots/complaints-table.png)

### Product → Category Grouped View (`/complaints`)
![Product and category grouped complaints view](docs/screenshots/complaints-grouped.png)

### Complaint Detail & Waveform Review (`/complaints/[id]`)
![Complaint detail page with waveform player and analysis editor](docs/screenshots/complaint-detail.png)

### Operations Analytics (`/analytics`)
![Complaint volume, category, priority, and product analytics](docs/screenshots/analytics.png)

## Documentation

Full architecture, ADRs (`0001`–`0004`), AI pipeline specs, evaluation report, model card (`docs/ai/limitations-and-privacy.md`), and guides live in [docs/README.md](docs/README.md).
