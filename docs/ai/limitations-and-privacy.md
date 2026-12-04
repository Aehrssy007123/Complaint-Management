# Limitations, Privacy & Model Card

## 1. Purpose

Provide a transparent Model Card and operational privacy specification covering the Speech-to-Text (`faster-whisper`), LLM analysis (`OpenAI` / `Anthropic`), and local multilingual embedding (`paraphrase-multilingual-MiniLM-L12-v2`) models used in the portal.

## 2. Inputs

- Raw voice complaint recordings (`.wav`, `.mp3`, `.m4a`, `.ogg`, `.webm`, `.flac`) in English, Hindi, Marathi, or Hinglish.
- Optional caller metadata (`customer_name`, `customer_phone`).

## 3. Outputs

- AES-256-GCM encrypted audio blobs at rest.
- MultiFernet-encrypted transcripts and PII columns in PostgreSQL.
- Structured triage fields (`product`, `category`, `summary`, `priority`, `sentiment`, `confidence`, `suggested_reply`, `key_issues`) and 384-d summary embeddings.

## 4. How It Works (Model Card & Privacy Guarantees)

### Model Inventory

| Component | Default Model | Execution Location | Data Exposure |
| --- | --- | --- | --- |
| Speech-to-Text | `faster-whisper` (`WHISPER_MODEL` from `.env`) | Local server / RQ worker | **Raw audio never leaves the server** |
| Complaint Analysis | `OpenAI` (`LLM_MODEL` from `.env`; `Anthropic` optional) | External LLM API | **Text transcript only** (`REDACT_PII_BEFORE_LLM=true` masks phone numbers) |
| Duplicate Embeddings | `paraphrase-multilingual-MiniLM-L12-v2` (384d) | Local server / RQ worker | **100% local**, no external embeddings API |

### Known Limitations & Bias Considerations

1. **Rural acoustic noise & dialect variance:** Background farm machinery, wind, GSM call compression (8 kHz narrowband), and regional Marathi/Hindi accents can raise transcription WER and reduce classification confidence.
2. **Code-switching (Hinglish / Marathi-English):** Technical product terms (`GBRU`, `NOVA`, `GSTIN`, `IoT`) spoken mid-sentence in Devanagari contexts may occasionally be transliterated phonetically; `catalog/products.yaml` includes Devanagari and English aliases to mitigate this.
3. **LLM confidence calibration:** Self-reported model `confidence` is heuristic, not calibrated probability; `CONFIDENCE_THRESHOLD` (`0.6`) and `"Unknown"` product gating conservatively route uncertain items to `needs_review = true`.
4. **Encrypted columns & search:** Because `transcript`, `transcript_en`, `customer_name`, and `customer_phone` are encrypted at the database level via `MultiFernet`, SQL `q` search operates on plain operational columns (`summary`, `product`, `priority_reason`, `original_filename`) rather than raw PII or full transcripts.

### Privacy & Retention Safeguards

- Audio is encrypted with chunked AES-256-GCM (`SHP_ENC1`) before disk/S3 write and decrypted only on demand for authenticated admin playback (`GET /api/v1/complaints/{id}/audio`).
- `SensitiveDataFilter` redacts phone numbers and API key patterns from application logs.
- Human-in-the-loop admin overrides preserve `ai_original` and write field diffs to `audit_log`.

## 5. Configuration (`.env` keys)

| Key | Description |
| --- | --- |
| `STT_PROVIDER` | Keep `faster_whisper` so raw audio never leaves the server |
| `REDACT_PII_BEFORE_LLM` | Masks phone numbers (`[PHONE_REDACTED]`) before sending transcripts to the LLM |
| `DATA_ENCRYPTION_KEYS` | Comma-separated Fernet keys for MultiFernet DB column encryption & key rotation |
| `AUDIO_ENCRYPTION_KEY` | Distinct 32-byte base64 key for AES-256-GCM audio encryption at rest |
| `CONFIDENCE_THRESHOLD` | Minimum confidence required before skipping `needs_review` |

## 6. Code Location

- Crypto & PII filtering: `apps/api/app/core/{crypto.py,logging.py}`, `apps/api/app/db/types.py`, `apps/api/app/services/pii_redaction.py`
- STT & Embeddings: `apps/api/app/adapters/{stt,embeddings}/`
- LLM & Analysis: `apps/api/app/adapters/llm/`, `apps/api/app/services/analysis_service.py`

## 7. API Endpoints Involved

- `POST /api/v1/complaints` (intake + AES-GCM encryption)
- `GET /api/v1/complaints/{id}/audio` (authenticated admin decryption + HTTP Range)
- `PATCH /api/v1/complaints/{id}/analysis` (admin review & correction)

## 8. Example

With `REDACT_PII_BEFORE_LLM=true`, an English transcript containing `"Call me on +91 9876543210"` is sent to the LLM as `"Call me on [PHONE_REDACTED]"`, while the decrypted caller phone remains securely encrypted at rest in `complaints.customer_phone`.

## 9. Failure Modes

- Switching `STT_PROVIDER` to `openai_whisper` sends raw audio externally and should only be enabled if privacy policy permits.
- Misconfigured identical `DATA_ENCRYPTION_KEYS` and `AUDIO_ENCRYPTION_KEY` is blocked at startup outside `APP_ENV=local`.

## 10. Tests

- `apps/api/tests/unit/test_crypto.py`
- `apps/api/tests/unit/test_analysis.py`
- `apps/api/tests/integration/test_postgres_integration.py`

## 11. Version History

| Version | Date | Change |
| --- | --- | --- |
| `v1.0.0` | 2026-12-05 | Added initial Model Card, limitations, and privacy documentation |
