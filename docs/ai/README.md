# AI Feature Documentation Standard

Every AI capability in this repository is documented under `docs/ai/` using the following required structure:

1. **Purpose**
2. **Inputs**
3. **Outputs**
4. **How it works**
5. **Configuration (`.env` keys)**
6. **Code location**
7. **API endpoints involved**
8. **Example**
9. **Failure modes**
10. **Tests**
11. **Version history**

## AI Feature Documents

| Document | Status / Phase | Description |
| --- | --- | --- |
| [pipeline.md](pipeline.md) | Phase 3–8 | End-to-end async upload-to-done orchestration & SSE events |
| [speech-to-text.md](speech-to-text.md) | Phase 3 | `faster-whisper` local transcription, VAD, segments, translation |
| [failure-handling.md](failure-handling.md) | Phase 3 | Failure states, safe messages, and retry flow |
| [complaint-analysis.md](complaint-analysis.md) | Phase 4 | LLM extraction schema, category definitions & edge cases |
| [prompts.md](prompts.md) | Phase 4 | Prompt version history and change log |
| [product-normalization.md](product-normalization.md) | Phase 4 | Mapping extracted names to `catalog/products.yaml` |
| [confidence-and-review.md](confidence-and-review.md) | Phase 4 | `CONFIDENCE_THRESHOLD` and `needs_review` gating |
| [sla-and-priority.md](sla-and-priority.md) | Phase 4 | Priority rules and SLA due-date computation |
| [human-in-the-loop.md](human-in-the-loop.md) | Phase 7 | Admin overrides, `ai_original` snapshot, audit logging |
| [duplicate-detection.md](duplicate-detection.md) | Phase 8 | `pgvector` cosine similarity within `DUPLICATE_WINDOW_DAYS` |
| [evaluation.md](evaluation.md) | Phase 9 | Measured benchmarks produced by `scripts/evaluate.py` |
| [limitations-and-privacy.md](limitations-and-privacy.md) | Phase 9 | Model card, known limitations, and PII protections |
