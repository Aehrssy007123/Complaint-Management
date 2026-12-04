# SLA Calculation & Priority Rules

## 1. Purpose

Assign consistent complaint triage priority (`Low`, `Medium`, `High`) based on explicit operational criteria and compute an exact SLA due timestamp (`sla_due_at`) for overdue tracking.

## 2. Inputs

- `priority`: Validated `ComplaintPriority` (`Low` | `Medium` | `High`).
- `reference_time`: Complaint `created_at` UTC timestamp (or current UTC time).
- `SLA_HIGH_HOURS`, `SLA_MEDIUM_HOURS`, `SLA_LOW_HOURS` from `.env`.

## 3. Outputs

- `priority`: `Low` | `Medium` | `High`
- `priority_reason`: Transcript-grounded justification
- `sla_due_at`: Timezone-aware UTC `datetime` persisted on `complaints.sla_due_at`

## 4. How It Works

1. Prompt `complaint_analysis.v1.md` instructs the LLM using strict rules:
   - **High:** Safety risk (gas leak, electrical shock, fire, injury), payment/refund/billing issue, repeat complaint, or angry customer experiencing a long delay or critical farm stoppage.
   - **Medium:** Functional problem with a partial workaround or non-critical degradation.
   - **Low:** Minor query or routine clarification.
2. `compute_sla_due_at()` adds the configured hour window to `complaint.created_at`:
   - `High` -> `+ SLA_HIGH_HOURS` (default `24h`)
   - `Medium` -> `+ SLA_MEDIUM_HOURS` (default `72h`)
   - `Low` -> `+ SLA_LOW_HOURS` (default `168h`)

## 5. Configuration (`.env` keys)

| Key | Default | Description |
| --- | --- | --- |
| `SLA_HIGH_HOURS` | `24` | Target resolution SLA hours for `High` priority |
| `SLA_MEDIUM_HOURS` | `72` | Target resolution SLA hours for `Medium` priority |
| `SLA_LOW_HOURS` | `168` | Target resolution SLA hours for `Low` priority |

## 6. Code Location

- Prompt rules: `apps/api/app/prompts/complaint_analysis.v1.md`
- Computation: `compute_sla_due_at` in `apps/api/app/services/analysis_service.py`
- Config: `apps/api/app/core/config.py`

## 7. API Endpoints Involved

- Persisted by the RQ worker; used by detail/list/analytics endpoints (Phases 5 & 8) for SLA countdowns and overdue flags.

## 8. Example

Complaint created at `2026-12-04T00:00:00Z` with `priority = "High"` and `SLA_HIGH_HOURS = 24`:
- `sla_due_at = 2026-12-05T00:00:00Z`

## 9. Failure Modes

- Non-positive `SLA_*_HOURS` fails fast at startup via Pydantic config validation.

## 10. Tests

- `apps/api/tests/unit/test_analysis.py::test_needs_review_and_sla_rules`

## 11. Version History

| Version | Date | Change |
| --- | --- | --- |
| `v0.2.0` | 2026-12-04 | Added explicit priority rules in prompt v1 and SLA due-date computation |
