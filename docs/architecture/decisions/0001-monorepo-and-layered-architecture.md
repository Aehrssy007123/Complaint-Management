# ADR 0001: Monorepo and Strictly Layered Backend Architecture

- **Status:** Accepted
- **Date:** 2026-12-04

## Context

The portal spans a Python FastAPI API, an RQ background worker sharing domain logic and database models, a Next.js TypeScript frontend, a shared product catalog (`catalog/products.yaml`), and living documentation (`docs/`). Keeping API contracts and AI schemas synchronized across separate repositories creates drift and integration bugs.

## Decision

1. Use a single monorepo containing `apps/api`, `apps/web`, `catalog`, and `docs`.
2. Enforce a strict backend layering model: `Router -> Service -> Repository -> DB`.
   - Routers handle HTTP/SSE transport and input validation only.
   - Services contain business rules and pipeline orchestration.
   - Repositories are the sole layer containing SQLAlchemy queries.
3. Generate frontend TypeScript types directly from FastAPI's `docs/api/openapi.json` via `openapi-typescript`, and route all frontend HTTP calls through `apps/web/lib/api-client.ts`.

## Consequences

- **Positive:** API contract mismatches fail at `tsc` build time rather than in production; the RQ worker and FastAPI API share one repository/service layer without duplication.
- **Negative:** Requires discipline to keep SQL out of services/routers and regenerate `api.generated.ts` whenever backend schemas change.
