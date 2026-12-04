# Confidence Threshold & Review Flagging

## 1. Purpose

Automatically flag low-confidence or unrecognized-product AI analyses for human review so operations admins prioritize verifying uncertain triage decisions.

## 2. Inputs

- `confidence`: Model self-reported certainty float in `[0.0, 1.0]`.
- `product`: Normalized canonical product string (`catalog/products.yaml` or `"Unknown"`).
- `CONFIDENCE_THRESHOLD`: Configured minimum acceptable confidence (default `0.6`).

## 3. Outputs

- `needs_review`: Boolean persisted on `complaints.needs_review` and snapshotted in `ai_original.needs_review`.

## 4. How It Works

`compute_needs_review()` sets `needs_review = True` whenever **either** condition holds:
1. `confidence < CONFIDENCE_THRESHOLD`, **or**
2. `normalized_product == "Unknown"`.

## 5. Configuration (`.env` keys)

| Key | Default | Description |
| --- | --- | --- |
| `CONFIDENCE_THRESHOLD` | `0.6` | Minimum confidence (`0.0`–`1.0`) required to skip mandatory review flagging |

## 6. Code Location

- Logic: `compute_needs_review` in `apps/api/app/services/analysis_service.py`
- Config validation: `CONFIDENCE_THRESHOLD` in `apps/api/app/core/config.py`

## 7. API Endpoints Involved

- Persisted during worker execution; surfaced in complaint detail/list endpoints (Phase 5) and admin UI (Phase 6/7).

## 8. Example

- `confidence = 0.55`, `product = "GBRU"` -> `needs_review = true`
- `confidence = 0.92`, `product = "Unknown"` -> `needs_review = true`
- `confidence = 0.85`, `product = "NOVA"` -> `needs_review = false`

## 9. Failure Modes

- Out-of-range `CONFIDENCE_THRESHOLD` (`< 0.0` or `> 1.0`) fails fast at startup in `core/config.py`.
- Model `confidence` outside `[0.0, 1.0]` fails Pydantic validation and triggers retry-once.

## 10. Tests

- `apps/api/tests/unit/test_analysis.py::test_needs_review_and_sla_rules`

## 11. Version History

| Version | Date | Change |
| --- | --- | --- |
| `v0.2.0` | 2026-12-04 | Added `CONFIDENCE_THRESHOLD` and `"Unknown"` product `needs_review` gating |
