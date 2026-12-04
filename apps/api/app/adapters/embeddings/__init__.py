"""Embeddings adapter factory."""

from __future__ import annotations

from app.adapters.embeddings.base import EmbeddingsAdapter, EmbeddingsError
from app.adapters.embeddings.sentence_transformers import SentenceTransformersEmbeddingsAdapter
from app.core.config import Settings


def create_embeddings_adapter(settings: Settings) -> EmbeddingsAdapter:
    """Instantiate the local sentence-transformers adapter from Settings."""
    return SentenceTransformersEmbeddingsAdapter(model_name=settings.EMBEDDING_MODEL)


__all__ = [
    "EmbeddingsAdapter",
    "EmbeddingsError",
    "SentenceTransformersEmbeddingsAdapter",
    "create_embeddings_adapter",
]
