## Summary
<!-- Briefly describe what this PR changes and why. -->

## Type of Change
- [ ] `feat` (new feature)
- [ ] `fix` (bug fix)
- [ ] `docs` (documentation only)
- [ ] `refactor` / `chore` / `test`

## Verification
- [ ] `ruff check` and `mypy` pass
- [ ] `pytest` passes
- [ ] `npm run lint` and `npm run typecheck` pass
- [ ] OpenAPI schema exported (`docs/api/openapi.json`) if API contracts changed

## Documentation Checklist (Required)
- [ ] If this PR modifies `prompts/`, `schemas/`, `adapters/`, or AI thresholds in `core/config.py`, the corresponding file(s) in `docs/ai/` have been updated.
- [ ] If this PR changes environment variables in `.env.example`, `docs/guides/environment.md` has been regenerated.
- [ ] If this PR introduces a significant architectural decision, an ADR in `docs/architecture/decisions/` has been added.
