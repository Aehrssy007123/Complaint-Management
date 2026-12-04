# Changelog

All notable changes to the **Shoption AI-Powered Complaint Management Portal** will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [0.2.0] - 2026-12-04

### Added
- **Phase 4:** `LLMAdapter` interface with `AnthropicLLMAdapter` and `OpenAILLMAdapter` (`LLM_MODEL` strictly from `.env`), versioned prompt `complaint_analysis.v1.md`, strict Pydantic v2 output validation (`ComplaintAnalysisOutput`) with automatic retry-once on validation failure, optional transcript phone-number redaction (`REDACT_PII_BEFORE_LLM`), `ProductCatalog` normalization against `catalog/products.yaml`, `CONFIDENCE_THRESHOLD` `needs_review` flagging, SLA due-date calculation, full `uploaded -> transcribing -> analyzing -> done` pipeline, and Phase 4 AI documentation (`complaint-analysis.md`, `prompts.md`, `product-normalization.md`, `confidence-and-review.md`, `sla-and-priority.md`).

## [0.1.0] - 2026-12-04

### Added
- **Phase 1:** Monorepo scaffold (`apps/api`, `apps/web`, `catalog/products.yaml`, `docs/`), root `.env.example`, `docker-compose.yml`, `Makefile`, CI skeleton with `docs/ai/` guard, initial ADRs (`0001`–`0004`), and `GET /api/v1/health`.
- **Phase 2:** PostgreSQL 16 + `pgvector` schema and Alembic initial migration (`users`, `complaints`, `status_history`, `audit_log`), `MultiFernet` `EncryptedText` column encryption, seekable chunked AES-256-GCM audio encryption at rest, Argon2id + JWT `httpOnly` cookie auth (`login`, `logout`, `me`), admin seed script, and `docs/architecture/security.md`.
- **Phase 3:** Public rate-limited `POST /api/v1/complaints` upload endpoint (size, MIME, magic-byte validation, AES-256-GCM encryption, `202 Accepted`), `POST /api/v1/complaints/{id}/retry`, `LocalStorageAdapter` + SigV4 `S3StorageAdapter`, `FasterWhisperSTTAdapter` (local VAD + English/Hindi/Marathi/Hinglish detection + local translation) + `OpenAIWhisperSTTAdapter`, RQ worker + Redis pub/sub SSE events, and AI docs (`pipeline.md`, `speech-to-text.md`, `failure-handling.md`).
