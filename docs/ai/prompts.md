# Prompt Templates & Version History

## 1. Purpose

Manage versioned, file-based LLM prompts so every complaint records the exact `prompt_version` used, enabling reproducible evaluations and safe prompt iteration.

## 2. Inputs

- `PROMPT_VERSION` from root `.env` (default: `v1`).
- Runtime variables injected into the template: `{{PRODUCT_CATALOG}}`, `{{DETECTED_LANGUAGE}}`, `{{TRANSCRIPT}}`.

## 3. Outputs

- `RenderedPrompt(version, system_prompt, user_prompt)` split at `---USER_PROMPT---`.

## 4. How It Works

1. Prompt templates live in `apps/api/app/prompts/complaint_analysis.<version>.md`.
2. `load_and_render_prompt()` reads the file for `PROMPT_VERSION`, splits system and user sections on `---USER_PROMPT---`, and injects the product catalog, detected language, and transcript.
3. `PipelineService` persists `prompt_version` on every analyzed `Complaint` row.

## 5. Configuration (`.env` keys)

| Key | Default | Description |
| --- | --- | --- |
| `PROMPT_VERSION` | `v1` | Selects `apps/api/app/prompts/complaint_analysis.<PROMPT_VERSION>.md` |

## 6. Code Location

- Prompt templates: `apps/api/app/prompts/complaint_analysis.v1.md`
- Loader: `apps/api/app/prompts/loader.py`

## 7. API Endpoints Involved

- Indirectly used during worker execution after `POST /api/v1/complaints` and `POST /api/v1/complaints/{id}/retry`.

## 8. Example

Template header delimiter in `complaint_analysis.v1.md`:

```markdown
...system instructions & schema...

---USER_PROMPT---
Customer detected language: {{DETECTED_LANGUAGE}}

English transcript to analyze:
"""
{{TRANSCRIPT}}
"""
```

## 9. Failure Modes

- Missing file for configured `PROMPT_VERSION` or missing `---USER_PROMPT---` delimiter raises `PromptLoadError` and transitions the complaint to `processing_state = "failed"`.

## 10. Tests

- `apps/api/tests/unit/test_analysis.py::test_prompt_loader_renders_v1_and_errors_on_missing_version`

## 11. Version History

| Prompt Version | Release | Summary of Changes |
| --- | --- | --- |
| `v1` | `v0.2.0` (2026-12-04) | Initial structured JSON prompt with 5 categories, edge-case guidance (`Product Bug` vs `Manufacturing Issue` vs `Assembling Issue`), explicit High/Medium/Low priority rules, English 2-sentence summary cap, customer-language `suggested_reply`, and strict grounding against hallucination. |
