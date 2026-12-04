"""LLM adapter factory selected via LLM_PROVIDER."""

from __future__ import annotations

from app.adapters.llm.anthropic import AnthropicLLMAdapter
from app.adapters.llm.base import LLMAdapter, LLMCompletionResult, LLMError, LLMTimeoutError
from app.adapters.llm.openai import OpenAILLMAdapter
from app.core.config import Settings


def create_llm_adapter(settings: Settings) -> LLMAdapter:
    """Instantiate the configured LLM provider from centralized Settings."""
    if settings.LLM_PROVIDER == "anthropic":
        return AnthropicLLMAdapter(
            api_key=settings.ANTHROPIC_API_KEY,
            model_name=settings.LLM_MODEL,
        )
    if settings.LLM_PROVIDER == "openai":
        return OpenAILLMAdapter(
            api_key=settings.OPENAI_API_KEY,
            model_name=settings.LLM_MODEL,
        )
    raise LLMError(f"Unsupported LLM_PROVIDER: {settings.LLM_PROVIDER}")


__all__ = [
    "AnthropicLLMAdapter",
    "LLMAdapter",
    "LLMCompletionResult",
    "LLMError",
    "LLMTimeoutError",
    "OpenAILLMAdapter",
    "create_llm_adapter",
]
