# ADR 0004: Provider Adapter Pattern and Versioned LLM Prompts

- **Status:** Accepted
- **Date:** 2026-12-04

## Context

AI models, LLM providers, object storage, and speech-to-text engines evolve rapidly. Hardcoding vendor SDK calls or prompt text inside business services makes switching providers risky and prevents attributing evaluation metrics to specific prompt revisions.

## Decision

1. Isolate all external systems behind abstract interfaces in `apps/api/app/adapters/<domain>/base.py` (`stt`, `llm`, `storage`, `embeddings`, `queue`), selected strictly by environment variables in `core/config.py` and injected via FastAPI `Depends()`.
2. Store LLM prompts as versioned Markdown templates in `apps/api/app/prompts/` (e.g., `complaint_analysis.v1.md`), selected via `PROMPT_VERSION` and persisted alongside every complaint (`prompt_version`, `stt_model`, `llm_model`).
3. Enforce a CI check requiring updates to `docs/ai/` whenever `prompts/`, `schemas/`, `adapters/`, or AI thresholds in `core/config.py` are modified.

## Consequences

- **Positive:** Swapping LLM or storage providers requires only `.env` changes; prompt regressions are traceable per complaint and measurable in `evaluate.py`.
- **Negative:** Adds minor boilerplate (`base.py` + factory wiring) for each new external capability.
