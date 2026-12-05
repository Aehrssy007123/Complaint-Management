# Complaint Analysis (LLM Extraction)

## 1. Purpose

Extract structured triage metadata, an English summary, caller sentiment, and a customer-language suggested reply from the English transcript produced by the Speech-to-Text stage, validated strictly via Pydantic v2.

## 2. Inputs

- `transcript_en`: English text transcript (with phone numbers redacted as `[PHONE_REDACTED]` when `REDACT_PII_BEFORE_LLM=true`). Raw audio is never sent to the LLM.
- `detected_language`: Customer's spoken language (`English` | `Hindi` | `Marathi` | `Hinglish`) used to generate `suggested_reply` in the customer's language.
- Formatted product catalog from `catalog/products.yaml`.

## 3. Outputs

All fields are validated by `ComplaintAnalysisOutput`:

| Field | Definition | Allowed Values / Constraints | Example |
| --- | --- | --- | --- |
| `product` | Product referenced in complaint | Canonical name from `catalog/products.yaml` or `"Unknown"` | `"GBRU"` |
| `category` | Primary complaint classification | `Late Delivery` \| `Product Bug` \| `Manufacturing Issue` \| `Invoice Issue` \| `Assembling Issue` | `"Manufacturing Issue"` |
| `summary` | Brief issue summary | English string, max 2 sentences (5–600 chars) | `"The customer reports gas leaking from a weld on the GBRU digester pipe. Replacement inspection is requested."` |
| `priority` | Triage urgency | `Low` \| `Medium` \| `High` | `"High"` |
| `priority_reason` | Justification for priority | Grounded string citing transcript facts | `"Gas leak poses an immediate safety risk."` |
| `sentiment` | Caller emotional tone | `Angry` \| `Frustrated` \| `Neutral` \| `Satisfied` | `"Angry"` |
| `confidence` | Model certainty score | Float in `[0.0, 1.0]` | `0.91` |
| `suggested_reply` | Draft next-step response | Polite text in `detected_language` | `"आम्ही तुमच्या तक्रारीची तात्काळ दखल घेतली आहे..."` |
| `key_issues` | Specific bulleted issues | Non-empty list of 1–10 strings | `["Gas leak at inlet weld", "Installation unserviceable"]` |

### Category Definitions & Edge Cases

| Category | Definition | Example | Commonly Confused Edge Cases |
| --- | --- | --- | --- |
| `Late Delivery` | Dispatch, transit, courier, or dealer handover delays | "Ordered Solar Pump Controller 12 days ago and it hasn't arrived." | vs `Invoice Issue`: on-time delivery with billing/refund error is `Invoice Issue`. |
| `Product Bug` | Software, firmware, IoT telemetry, sensor calibration, or app sync faults | "IoT Soil Moisture Sensor powers on but app shows 0% moisture and offline." | vs `Manufacturing Issue`: software/firmware/telemetry logic = `Product Bug`; physical crack/leak/burnt component = `Manufacturing Issue`. |
| `Manufacturing Issue` | Factory hardware defects, leaks, cracks, motor burnout, or damaged parts out of box | "GBRU digester pipe arrived with a weld leak on day one." | vs `Assembling Issue`: broken/faulty part from factory = `Manufacturing Issue`; intact parts that fail field fitting/mounting = `Assembling Issue`. |
| `Invoice Issue` | Wrong GSTIN, overbilling, missing tax invoice, subsidy/discount or refund dispute | "Dealer billed extra GST on NOVA invoice and GSTIN is wrong." | Unrefunded cancellation payments always map to `Invoice Issue` (High priority). |
| `Assembling Issue` | Site installation, alignment, wiring, missing bolts/brackets, or setup manual issues | "Electric Chaff Cutter stand holes do not align with motor plate." | Missing assembly bolts/instructions = `Assembling Issue`; cracked bracket out of box = `Manufacturing Issue`. |

## 4. How It Works

1. `AnalysisService.analyze()` optionally redacts phone numbers (`REDACT_PII_BEFORE_LLM`).
2. Loads versioned prompt `apps/api/app/prompts/complaint_analysis.<PROMPT_VERSION>.md`.
3. Invokes `LLMAdapter.generate_json()` (`OpenAILLMAdapter` by default, or `AnthropicLLMAdapter`, `GeminiLLMAdapter`, or `MockLLMAdapter` selected via `LLM_PROVIDER`) with `LLM_MODEL` and `LLM_TIMEOUT_SECONDS`.
4. Strips optional markdown fences and validates against `ComplaintAnalysisOutput` (including `<= 2` sentences on `summary`).
5. On JSON or Pydantic validation failure, retries **once** with the previous output and exact validation error appended.
6. Snapshots the initial output into `ai_original` (JSONB) and stores `prompt_version` and `llm_model`.

## 5. Configuration (`.env` keys)

| Key | Description |
| --- | --- |
| `LLM_PROVIDER` | `openai` (primary default) \| `anthropic` \| `gemini` \| `mock` (disallowed in `production`) |
| `LLM_MODEL` | Exact model identifier passed to the configured provider (never hardcoded) |
| `LLM_TIMEOUT_SECONDS` | Request timeout in seconds for LLM API calls (default `60`) |
| `OPENAI_API_KEY` | OpenAI API key (required when `LLM_PROVIDER=openai`) |
| `ANTHROPIC_API_KEY` | Anthropic API key (required when `LLM_PROVIDER=anthropic`) |
| `GEMINI_API_KEY` | Google Gemini API key (required when `LLM_PROVIDER=gemini`) |
| `PROMPT_VERSION` | Prompt file version selector (e.g. `v1`) |
| `REDACT_PII_BEFORE_LLM` | Boolean toggle for phone-number redaction before LLM calls |

## 6. Code Location

- Adapters: `apps/api/app/adapters/llm/{base.py,openai.py,anthropic.py,gemini.py,mock.py,__init__.py}`
- Schema: `apps/api/app/schemas/analysis.py`
- Service: `apps/api/app/services/analysis_service.py`
- PII Redaction: `apps/api/app/services/pii_redaction.py`

## 7. API Endpoints Involved

- Triggered asynchronously by `POST /api/v1/complaints` and `POST /api/v1/complaints/{id}/retry`.

## 8. Example

```json
{
  "product": "NOVA",
  "category": "Invoice Issue",
  "summary": "Dealer charged extra GST on the NOVA invoice. Customer requests a corrected tax invoice.",
  "priority": "High",
  "priority_reason": "Billing/GST discrepancy reported by customer.",
  "sentiment": "Angry",
  "confidence": 0.88,
  "suggested_reply": "आम्ही तुमच्या बिलाची तपासणी करून त्वरित सुधारित प्रत पाठवतो.",
  "key_issues": ["Extra GST billed", "Incorrect GSTIN"]
}
```

## 9. Failure Modes

- **Repeated invalid JSON / schema error:** Fails after 1 retry, raising `AnalysisValidationError` -> `processing_state = "failed"`.
- **Provider timeout / API error:** Raises `LLMTimeoutError` / `LLMError` -> `processing_state = "failed"` with a safe error message.

## 10. Tests

- `apps/api/tests/unit/test_analysis.py` (retry-once recovery, double-failure rejection, >2 sentence summary rejection, PII redaction, Anthropic/OpenAI adapter mocks)

## 11. Version History

| Version | Date | Change |
| --- | --- | --- |
| `v0.2.0` | 2026-12-04 | Initial Anthropic/OpenAI adapters, Pydantic validation with retry-once, and PII redaction |
