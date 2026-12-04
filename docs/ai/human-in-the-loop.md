# Human-in-the-Loop Review & Admin Overrides

## 1. Purpose

Allow operations admins to review, verify, and correct AI-extracted complaint fields (`product`, `category`, `priority`, `priority_reason`, `sentiment`, `summary`, `needs_review`) while preserving the original AI output snapshot (`ai_original`) and recording every override in an immutable `audit_log`.

## 2. Inputs

- `PATCH /api/v1/complaints/{id}/analysis` JSON payload (`AnalysisCorrectionRequest`) containing one or more edited fields.
- Authenticated admin actor (`current_user.id` from JWT cookie).

## 3. Outputs

- Updated `Complaint` row with `admin_corrected = true` (and recalculated `sla_due_at` if `priority` changed).
- Unmodified `ai_original` JSONB snapshot preserved for evaluation and audit comparison.
- New `AuditLog` row (`action = "analysis_corrected"`, `changes = {field: {"old": ..., "new": ...}}`).

## 4. How It Works

1. Complaints with low confidence (`< CONFIDENCE_THRESHOLD`) or `"Unknown"` product are flagged `needs_review = true`.
2. In the Complaint Detail view (`/complaints/[id]`), admins listen to decrypted audio via the `wavesurfer.js` waveform and click-to-seek transcript.
3. Every suggested field shows a `"Suggested"` indicator until edited; saving changes sets `"Corrected by admin"` and lets reviewers toggle `"View original"` to inspect `ai_original`.
4. `ComplaintService.update_analysis()` normalizes any edited `product` against `catalog/products.yaml`, recomputes `sla_due_at` on priority change, computes field-level diffs, and writes to `audit_log` inside the same database transaction.

## 5. Configuration (`.env` keys)

| Key | Description |
| --- | --- |
| `CONFIDENCE_THRESHOLD` | Controls automatic `needs_review` flagging on initial analysis |
| `SLA_HIGH_HOURS` / `SLA_MEDIUM_HOURS` / `SLA_LOW_HOURS` | Used when recalculating `sla_due_at` after an admin priority override |

## 6. Code Location

- Backend endpoint & service: `apps/api/app/api/v1/complaints.py`, `apps/api/app/services/complaint_service.py`
- Repository & audit log model: `apps/api/app/repositories/complaint_repo.py`, `apps/api/app/models/audit_log.py`
- Frontend editor & detail view: `apps/web/features/complaints/{analysis-editor.tsx,complaint-detail-view.tsx}`

## 7. API Endpoints Involved

- `GET /api/v1/complaints/{id}`
- `PATCH /api/v1/complaints/{id}/analysis`
- `GET /api/v1/complaints/{id}/history`

## 8. Example

Request (`PATCH /api/v1/complaints/{id}/analysis`):

```json
{
  "category": "Manufacturing Issue",
  "priority": "High",
  "needs_review": false
}
```

Resulting `audit_log` diff:

```json
{
  "category": {"old": "Product Bug", "new": "Manufacturing Issue"},
  "priority": {"old": "Medium", "new": "High"},
  "needs_review": {"old": true, "new": false}
}
```

## 9. Failure Modes

- Empty patch payload (no fields set) is rejected with `422 Unprocessable Entity`.
- Unauthenticated requests are rejected with `401 Unauthorized`.

## 10. Tests

- `apps/api/tests/unit/test_complaints_api.py::test_status_history_and_admin_analysis_correction`

## 11. Version History

| Version | Date | Change |
| --- | --- | --- |
| `v0.4.0` | 2026-12-04 | Added two-column detail UI with `wavesurfer.js` waveform, click-to-seek transcript, admin overrides, and `human-in-the-loop.md` |
