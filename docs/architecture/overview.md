# System Architecture Overview

## Purpose

The Shoption Complaint Management Portal captures voice recordings from farmers and dealers across India (English, Hindi, Marathi, and Hinglish), transcribes audio locally without sharing raw recordings with third parties, extracts structured complaint metadata using an LLM, and presents an operations dashboard for triage, correction, and SLA tracking.

## High-Level Component Diagram

```mermaid
flowchart TB
    subgraph Client["Browser (Next.js 14 App Router)"]
        PUB["Public Upload Page"]
        ADM["Admin Dashboard & Detail View"]
        CLIENT["lib/api-client.ts (OpenAPI typed)"]
        PUB --> CLIENT
        ADM --> CLIENT
    end

    subgraph Backend["FastAPI API (apps/api)"]
        RTR["API v1 Routers (HTTP + SSE)"]
        SVC["Services Layer"]
        REPO["Repositories (SQLAlchemy 2.0)"]
        ADP["External Adapters (STT / LLM / Storage / Embeddings / Queue)"]
        RTR --> SVC
        SVC --> REPO
        SVC --> ADP
    end

    subgraph Worker["RQ Background Worker"]
        TASK["Pipeline Job (STT -> LLM -> Embeddings)"]
        TASK --> ADP
        TASK --> REPO
    end

    subgraph Infra["Infrastructure"]
        PG[("PostgreSQL 16 + pgvector")]
        RD[("Redis 7 (RQ + Pub/Sub)")]
        FS[("Encrypted Audio Storage (Local / S3)")]
    end

    CLIENT -->|"/api/v1 (httpOnly JWT cookie + SSE)"| RTR
    REPO --> PG
    ADP --> RD
    ADP --> FS
    RD --> TASK
```

## Async Processing Pipeline

```mermaid
stateDiagram-v2
    [*] --> uploaded: POST /api/v1/complaints (202 Accepted)
    uploaded --> transcribing: RQ worker picks up job
    transcribing --> analyzing: faster-whisper segments + translation ready
    analyzing --> done: Pydantic-validated LLM output + embedding + SLA saved
    transcribing --> failed: Silent/unintelligible audio or STT error
    analyzing --> failed: LLM timeout or repeated invalid JSON
    failed --> uploaded: POST /api/v1/complaints/{id}/retry
```

## Layering & Boundaries

1. **Routers (`app/api/v1/`)**: HTTP request parsing, auth/rate-limit dependencies, and response serialization only. No business logic or SQL.
2. **Services (`app/services/`)**: Orchestration, SLA computation, confidence gating, product normalization, and audit trail rules.
3. **Repositories (`app/repositories/`)**: The only layer permitted to construct and execute SQLAlchemy queries.
4. **Adapters (`app/adapters/<domain>/`)**: Abstract interfaces (`base.py`) with concrete implementations selected via `core/config.py` and injected with `FastAPI Depends()`.
5. **Frontend (`apps/web/`)**: Feature folders (`features/upload`, `features/auth`, `features/complaints`, `features/analytics`) using `lib/api-client.ts` and types generated from `docs/api/openapi.json`.
