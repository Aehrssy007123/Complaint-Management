"""Abstract LLM adapter interface and domain error types."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass


class LLMError(RuntimeError):
    """Base error raised by LLM adapters with a safe message."""


class LLMTimeoutError(LLMError):
    """Raised when an LLM API call exceeds the configured timeout."""


@dataclass(frozen=True)
class LLMCompletionResult:
    """Raw completion returned by an LLM adapter."""

    raw_text: str
    model_name: str


class LLMAdapter(ABC):
    """Abstract structured-JSON LLM provider selected via LLM_PROVIDER."""

    @abstractmethod
    def generate_json(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        previous_output: str | None = None,
        validation_error: str | None = None,
    ) -> LLMCompletionResult:
        """Invoke the configured LLM and return raw JSON text + model identifier."""
