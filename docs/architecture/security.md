# Security Architecture

This document defines the security controls, cryptographic design, authentication model, and operational practices for the **Shoption Complaint Management Portal**.

## 1. Security Boundaries & Data Classification

| Data Class | Examples | Storage & Protection |
| --- | --- | --- |
| **Raw Audio Recordings** | Farmer/dealer voice uploads (`.wav`, `.mp3`, `.m4a`, `.ogg`, `.webm`) | Encrypted at rest with **AES-256-GCM** before writing to local or S3 storage. Raw audio never leaves the server. |
| **Transcripts & Customer PII** | `transcript`, `transcript_en`, `customer_name`, `customer_phone` | Encrypted at the PostgreSQL column level with **`MultiFernet`** (`EncryptedText` TypeDecorator). |
| **Operational Triage Fields** | `product`, `category`, `priority`, `status`, `created_at` | Plain indexed columns so filtering, sorting, and SLA queries remain fast without exposing PII. |
| **Credentials & Tokens** | Admin passwords, JWT secrets, API keys, Fernet/AES keys | Passwords hashed with **Argon2id**; secrets reside only in root `.env` (gitignored) and are loaded strictly in `app/core/config.py`. |

## 2. Audio Encryption at Rest (AES-256-GCM)

- **Key:** `AUDIO_ENCRYPTION_KEY` (32-byte / 256-bit key, base64-encoded).
- **Format (`SHP_ENC1`):**
  - 20-byte header: `magic` (`SHP_ENC1`), `chunk_size` (64 KiB plaintext), `plaintext_size` (uint64).
  - Sequential chunks: each chunk uses a fresh 12-byte CSPRNG nonce (`os.urandom(12)`) and AES-256-GCM encryption with Additional Authenticated Data (`magic + chunk_index + plaintext_size`), followed by a 16-byte authentication tag.
- **Why chunked GCM?**
  - Prevents chunk reordering, truncation, or cross-file splicing via AAD binding.
  - Supports `O(range)` decryption for authenticated admin `GET /api/v1/complaints/{id}/audio` HTTP `Range` seeking without loading or decrypting unrelated audio segments.

## 3. Database Column Encryption & Key Rotation (`MultiFernet`)

- `EncryptedText` wraps `MultiFernet` initialized from comma-separated `DATA_ENCRYPTION_KEYS`.
- The **first key** encrypts all new writes; **all listed keys** are attempted during decryption.
- **Zero-downtime rotation procedure:**
  1. Prepend the newly generated Fernet key to `DATA_ENCRYPTION_KEYS` (keeping the previous key second).
  2. Restart API and worker services so new writes use the new primary key while existing rows remain readable.
  3. Run a background rotation pass using `rotate_text_token()` to re-encrypt legacy rows under the primary key.
  4. Remove the retired key from `DATA_ENCRYPTION_KEYS`.

## 4. Authentication & Session Cookies

- **Password hashing:** `argon2-cffi` configured explicitly with `Type.ID` (**Argon2id**).
- **Session transport:** Signed `HS256` JWT stored in an `httpOnly`, `SameSite=Strict` cookie (`shoption_access_token`), preventing JavaScript (`document.cookie`) access and CSRF via cross-site form submissions.
- **Secure flag:** Controlled by `COOKIE_SECURE` (default `false` for local HTTP) and automatically forced `true` whenever `APP_ENV` is `staging` or `production`, or `API_BASE_URL` uses `https://` (`Settings.cookie_secure`).
- **Endpoints:**
  - `POST /api/v1/auth/login` — verifies credentials and sets session cookie.
  - `POST /api/v1/auth/logout` — clears session cookie.
  - `GET /api/v1/auth/me` — returns active admin user profile or `401`.

## 5. Transport, CORS, Headers, and Logging Controls

- **CORS:** Restricted strictly to `[WEB_BASE_URL]` with `allow_credentials=True`.
- **Security Headers:** `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: strict-origin-when-cross-origin`, `Permissions-Policy: camera=(), geolocation=(), microphone=(self)`, and `Strict-Transport-Security` in production/HTTPS.
- **Logging Hygiene:** `SensitiveDataFilter` redacts phone-like digit sequences and API token patterns (`sk-*`, `Bearer *`) before writing logs. Transcripts, PII, internal file paths, and secrets are never logged or returned in error payloads.
- **LLM Privacy Controls (Phase 4):** Only text transcripts are sent to external LLM APIs (never raw audio), with optional regex phone-number redaction (`REDACT_PII_BEFORE_LLM=true`).
