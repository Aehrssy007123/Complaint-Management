# ADR 0002: PostgreSQL 16 with pgvector and Local Multilingual Embeddings

- **Status:** Accepted
- **Date:** 2026-12-04

## Context

Complaint triage requires filtering by structured columns (`product`, `category`, `priority`, `status`, `created_at`), transactional status history and audit logs, AND semantic similarity search within a rolling time window to flag repeat or duplicate complaints across English, Hindi, and Marathi transcripts.

## Decision

1. Use **PostgreSQL 16** with the **`pgvector`** extension (`vector(384)`) as the sole database.
2. Generate 384-dimensional embeddings locally using `sentence-transformers` (`paraphrase-multilingual-MiniLM-L12-v2`) rather than calling an external embeddings API.
3. Index embeddings with `ivfflat`/`hnsw` for cosine similarity queries scoped by `DUPLICATE_WINDOW_DAYS`.

## Consequences

- **Positive:** Single ACID datastore for relational records, encrypted PII columns, and vector search; zero external embeddings API cost or data leakage; deterministic local inference.
- **Negative:** Worker container requires sufficient RAM/CPU to load the `sentence-transformers` model locally.
