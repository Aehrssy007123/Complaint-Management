# Duplicate & Similar Complaint Detection

## 1. Purpose

Identify repeat or related customer complaints across English, Hindi, Marathi, and Hinglish submissions within a rolling time window using local 384-dimensional multilingual embeddings stored in PostgreSQL (`pgvector`).

## 2. Inputs

- `summary`: Concise English summary produced by the LLM analysis stage.
- Query complaint UUID for `GET /api/v1/complaints/{id}/similar`.

## 3. Outputs

- `complaints.embedding`: `vector(384)` column indexed with HNSW (`vector_cosine_ops`).
- Ranked list of up to 5 similar complaints with `similarity_score` (`0.0`–`1.0`) exceeding `DUPLICATE_SIMILARITY_THRESHOLD` within `DUPLICATE_WINDOW_DAYS`.

## 4. How It Works

1. `SentenceTransformersEmbeddingsAdapter` loads `EMBEDDING_MODEL` (`paraphrase-multilingual-MiniLM-L12-v2`) locally on the worker (no external embeddings API calls).
2. `PipelineService` encodes `analyzed.analysis.summary` with `normalize_embeddings=True` and persists the 384-d vector in `complaints.embedding`.
3. `ComplaintRepository.find_similar()` executes a `pgvector` cosine distance query (`1.0 - embedding.cosine_distance(target)`), excluding the target complaint itself and filtering to `[created_at - DUPLICATE_WINDOW_DAYS, created_at + DUPLICATE_WINDOW_DAYS]` where similarity `>= DUPLICATE_SIMILARITY_THRESHOLD`.

## 5. Configuration (`.env` keys)

| Key | Default | Description |
| --- | --- | --- |
| `EMBEDDING_MODEL` | `paraphrase-multilingual-MiniLM-L12-v2` | Local sentence-transformers model (384 dimensions) |
| `DUPLICATE_SIMILARITY_THRESHOLD` | `0.82` | Minimum cosine similarity required to surface a match |
| `DUPLICATE_WINDOW_DAYS` | `30` | Symmetric lookback/lookahead day window around `created_at` |

## 6. Code Location

- Adapter: `apps/api/app/adapters/embeddings/{base.py,sentence_transformers.py,__init__.py}`
- Pipeline persistence: `apps/api/app/services/pipeline_service.py`
- Query & API: `apps/api/app/repositories/complaint_repo.py`, `apps/api/app/services/complaint_service.py`, `apps/api/app/api/v1/complaints.py`
- UI panel: `apps/web/features/complaints/complaint-detail-view.tsx`

## 7. API Endpoints Involved

- `GET /api/v1/complaints/{id}/similar`

## 8. Example

```json
{
  "items": [
    {
      "id": "a7b4f21c-91a0-49f1-82d0-15d68cc29f31",
      "product": "GBRU",
      "category": "Manufacturing Issue",
      "summary": "Customer reports gas leak near GBRU inlet pipe.",
      "similarity_score": 0.9421
    }
  ]
}
```

## 9. Failure Modes

- Empty summary text raises `EmbeddingsError` and transitions the complaint to `processing_state = "failed"`.
- Complaints without an embedding (in-flight or failed prior to analysis) return an empty `items` list cleanly.

## 10. Tests

- `apps/api/tests/unit/test_phase8_sse_embeddings_analytics.py` (384-d encoding, empty-text rejection, cosine threshold & window filtering)

## 11. Version History

| Version | Date | Change |
| --- | --- | --- |
| `v0.5.0` | 2026-12-04 | Added local `sentence-transformers` embeddings, `pgvector` similarity endpoint, and detail UI list |
