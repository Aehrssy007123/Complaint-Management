# Product Normalization

## 1. Purpose

Normalize free-form product names extracted by the LLM against Shoption's canonical product catalog (`catalog/products.yaml`) so dashboard grouping, filtering, and analytics remain consistent across English, Hindi, and Marathi variations.

## 2. Inputs

- Raw `product` string emitted by `ComplaintAnalysisOutput` (e.g. `"Shoption GBRU 5kW Unit"`, `"गोबर गॅस"`, `"Soil Sensor"`, `"Unknown"`).
- Canonical catalog definitions in `catalog/products.yaml`.

## 3. Outputs

- Canonical `product` string matching `canonical_name` in `catalog/products.yaml`, or `"Unknown"` if no catalog entry matches.

## 4. How It Works

1. `get_product_catalog()` parses `catalog/products.yaml` once (cached via `@lru_cache`).
2. `ProductCatalog.normalize()` normalizes punctuation and casing (`_normalize_token()`).
3. Performs exact lookup across `id`, `canonical_name`, and `aliases` (including Hindi/Marathi Devanagari aliases).
4. Falls back to longest-phrase word-boundary matching (e.g., `"Shoption GBRU 5kW Unit"` -> `"GBRU"`).
5. Unmatched or sentinel strings (`""`, `"none"`, `"other"`, `"n/a"`, `"not specified"`) normalize to `"Unknown"`.

## 5. Configuration (`.env` keys)

- No dedicated `.env` flag; catalog path is resolved from `catalog/products.yaml`.

## 6. Code Location

- Catalog YAML: `catalog/products.yaml`
- Normalizer: `apps/api/app/services/product_catalog.py`
- Invoked by: `apps/api/app/services/analysis_service.py`

## 7. API Endpoints Involved

- Populates `complaint.product` (consumed by Phase 5 list/filter/grouped endpoints and `GET /api/v1/products`).

## 8. Example

- `"गोबर गॅस"` -> `"GBRU"`
- `"Nova Machine"` -> `"NOVA"`
- `"Soil Sensor"` -> `"IoT Soil Moisture Sensor"`
- `"Unlisted Tractor Part"` -> `"Unknown"`

## 9. Failure Modes

- Missing `catalog/products.yaml` raises `FileNotFoundError` at startup/worker load.
- Unrecognized product names default safely to `"Unknown"`, which triggers `needs_review = true`.

## 10. Tests

- `apps/api/tests/unit/test_analysis.py::test_product_catalog_normalization`

## 11. Version History

| Version | Date | Change |
| --- | --- | --- |
| `v0.2.0` | 2026-12-04 | Initial YAML catalog loader, multilingual alias lookup, and compound-phrase matching |
