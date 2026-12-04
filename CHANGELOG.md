# Changelog

All notable changes to the **Shoption AI-Powered Complaint Management Portal** will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [1.0.0] - 2026-12-05

### Added
- **Phase 9:** Demo dataset seed script (`apps/api/scripts/seed.py`, 25 multilingual complaints across all 5 categories and 7 products + `Unknown`), PostgreSQL + `pgvector` integration tests (`apps/api/tests/integration/test_postgres_integration.py`), offline AI evaluation benchmark (`apps/api/scripts/evaluate.py`, `eval_dataset.json`, measured STT WER baseline in `docs/ai/evaluation.md`), AI model card and privacy limits (`docs/ai/limitations-and-privacy.md`), Playwright E2E test suite (`apps/web/tests/e2e/portal.spec.ts`), real UI screenshots under `docs/screenshots/`, updated `README.md`, and WaveSurfer cookie credentials fix + complaints table `Created` column date fix.

## [0.5.0] - 2026-12-04

### Added
- **Phase 8:** Local `sentence-transformers` embeddings adapter (`paraphrase-multilingual-MiniLM-L12-v2`, 384 dims) persisted into `pgvector`, `GET /api/v1/complaints/{id}/similar` duplicate detection endpoint and detail panel, Redis pub/sub SSE stream (`GET /api/v1/complaints/stream`) wired to `useComplaintStream` for live processing updates, `GET /api/v1/analytics/summary` + Recharts analytics dashboard (`/analytics`), SLA countdown/overdue badges in the complaints table, and `docs/ai/duplicate-detection.md`.

## [0.4.0] - 2026-12-04

### Added
- **Phase 7:** Two-column Complaint Detail page (`/complaints/[id]`) featuring `wavesurfer.js` waveform playback over authenticated HTTP Range audio streaming, click-to-seek transcript with active segment highlighting, English translation toggle, admin analysis override form (`Suggested` vs `Corrected by admin` + original AI comparison), copyable suggested reply, operational status dropdown + timeline, SLA countdown/overdue badge, failed-item retry button, and `docs/ai/human-in-the-loop.md`.

## [0.3.0] - 2026-12-04

### Added
- **Phase 5:** Complaint query/management API endpoints (`GET /api/v1/complaints` with filters/sort/pagination, `GET /api/v1/complaints/grouped`, `GET /api/v1/complaints/{id}`, `GET /api/v1/complaints/{id}/audio` with AES-256-GCM chunked HTTP `Range` decryption, `PATCH /api/v1/complaints/{id}/status` writing `status_history`, `PATCH /api/v1/complaints/{id}/analysis` preserving `ai_original` and writing `audit_log`, `GET /api/v1/complaints/{id}/history`, `GET /api/v1/complaints/export.csv`, and `GET /api/v1/products`), plus updated API docs.
- **Phase 6:** Next.js 14 App Router UI with calm neutral-gray + single green-accent design: public voice recording upload page, admin login + middleware route guard, slim sidebar admin shell with dark mode toggle, TanStack Table complaints list with sorting/pagination, Product → Category collapsible grouped view, full filter bar, and CSV export link.

## [0.2.0] - 2026-12-04

### Added
- **Phase 4:** `LLMAdapter` interface with `AnthropicLLMAdapter` and `OpenAILLMAdapter` (`LLM_MODEL` strictly from `.env`), versioned prompt `complaint_analysis.v1.md`, strict Pydantic v2 output validation (`ComplaintAnalysisOutput`) with automatic retry-once on validation failure, optional transcript phone-number redaction (`REDACT_PII_BEFORE_LLM`), `ProductCatalog` normalization against `catalog/products.yaml`, `CONFIDENCE_THRESHOLD` `needs_review` flagging, SLA due-date calculation, full `uploaded -> transcribing -> analyzing -> done` pipeline, and Phase 4 AI documentation (`complaint-analysis.md`, `prompts.md`, `product-normalization.md`, `confidence-and-review.md`, `sla-and-priority.md`).

## [0.1.0] - 2026-12-04

### Added
- **Phase 1:** Monorepo scaffold (`apps/api`, `apps/web`, `catalog/products.yaml`, `docs/`), root `.env.example`, `docker-compose.yml`, `Makefile`, CI skeleton with `docs/ai/` guard, initial ADRs (`0001`–`0004`), and `GET /api/v1/health`.
- **Phase 2:** PostgreSQL 16 + `pgvector` schema and Alembic initial migration (`users`, `complaints`, `status_history`, `audit_log`), `MultiFernet` `EncryptedText` column encryption, seekable chunked AES-256-GCM audio encryption at rest, Argon2id + JWT `httpOnly` cookie auth (`login`, `logout`, `me`), admin seed script, and `docs/architecture/security.md`.
- **Phase 3:** Public rate-limited `POST /api/v1/complaints` upload endpoint (size, MIME, magic-byte validation, AES-256-GCM encryption, `202 Accepted`), `POST /api/v1/complaints/{id}/retry`, `LocalStorageAdapter` + SigV4 `S3StorageAdapter`, `FasterWhisperSTTAdapter` (local VAD + English/Hindi/Marathi/Hinglish detection + local translation) + `OpenAIWhisperSTTAdapter`, RQ worker + Redis pub/sub SSE events, and AI docs (`pipeline.md`, `speech-to-text.md`, `failure-handling.md`).
