# ADR 0003: Local Speech-to-Text and Encrypted Audio/PII Storage

- **Status:** Accepted
- **Date:** 2026-12-04

## Context

Farmer and dealer call recordings frequently contain phone numbers, personal names, and regional spoken Marathi/Hindi/Hinglish context. Sending raw audio to third-party transcription APIs increases privacy exposure and vendor lock-in.

## Decision

1. Run **`faster-whisper`** locally inside the RQ worker as the default STT provider so raw audio never leaves the server.
2. Encrypt all uploaded audio files at rest with **AES-256-GCM** before persisting to storage, decrypting only on demand for authenticated admin playback (`GET /api/v1/complaints/{id}/audio` with HTTP Range support).
3. Encrypt `transcript`, `transcript_en`, `customer_name`, and `customer_phone` at the database column level using a custom SQLAlchemy `EncryptedText` type backed by `MultiFernet` (supporting seamless key rotation).
4. Optionally redact phone numbers from transcripts (`REDACT_PII_BEFORE_LLM=true`) before sending text to the LLM provider.

## Consequences

- **Positive:** Strong privacy posture for rural customer recordings and PII while keeping operational columns (`product`, `category`, `priority`, `status`, `created_at`) filterable in SQL.
- **Negative:** Local Whisper CPU/GPU sizing must match expected upload concurrency; encrypted columns cannot be searched directly via SQL `ILIKE`.
