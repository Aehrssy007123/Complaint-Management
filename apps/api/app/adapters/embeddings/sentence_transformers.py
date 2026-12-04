"""Local sentence-transformers multilingual embedding adapter (384 dims)."""

from __future__ import annotations

from typing import Any

from app.adapters.embeddings.base import EmbeddingsAdapter, EmbeddingsError


class SentenceTransformersEmbeddingsAdapter(EmbeddingsAdapter):
    """Computes 384-d cosine-normalized embeddings locally using sentence-transformers."""

    def __init__(self, *, model_name: str) -> None:
        self._model_name = model_name
        self._model: Any = None

    @property
    def model_name(self) -> str:
        return self._model_name

    def _get_model(self) -> Any:
        if self._model is None:
            from sentence_transformers import SentenceTransformer

            self._model = SentenceTransformer(self._model_name)
        return self._model

    def embed_text(self, text: str) -> list[float]:
        """Encode `text` into a normalized 384-float embedding vector."""
        cleaned = text.strip()
        if not cleaned:
            raise EmbeddingsError("Cannot generate embedding for empty text.")
        try:
            model = self._get_model()
            vector = model.encode(cleaned, normalize_embeddings=True)
            return [float(x) for x in vector.tolist()]
        except Exception as exc:
            raise EmbeddingsError("Local embedding generation failed.") from exc
