"""Abstract local embeddings adapter interface."""

from __future__ import annotations

from abc import ABC, abstractmethod


class EmbeddingsError(RuntimeError):
    """Raised when local embedding generation fails."""


class EmbeddingsAdapter(ABC):
    """Abstract text embedding provider (must run locally, no external API)."""

    @property
    @abstractmethod
    def model_name(self) -> str:
        """Return configured embedding model identifier."""

    @abstractmethod
    def embed_text(self, text: str) -> list[float]:
        """Generate a normalized 384-dimensional embedding vector for `text`."""
