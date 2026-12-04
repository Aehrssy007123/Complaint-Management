"""Anthropic (Claude) LLM adapter (optional alternative) using the Anthropic SDK."""

from __future__ import annotations

from typing import Any

import anthropic
from anthropic.types import MessageParam

from app.adapters.llm.base import (
    LLMAdapter,
    LLMAuthError,
    LLMCompletionResult,
    LLMError,
    LLMModelNotFoundError,
    LLMRateLimitError,
    LLMTimeoutError,
)
from app.core.logging import redact_sensitive_text


class AnthropicLLMAdapter(LLMAdapter):
    """Calls Anthropic Messages API using `LLM_MODEL` from configuration."""

    def __init__(
        self,
        *,
        api_key: str,
        model_name: str,
        timeout_seconds: int = 60,
        client: Any | None = None,
    ) -> None:
        self._model_name = model_name
        self._client = client or anthropic.Anthropic(
            api_key=api_key,
            timeout=float(timeout_seconds),
        )

    def generate_json(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        previous_output: str | None = None,
        validation_error: str | None = None,
    ) -> LLMCompletionResult:
        """Request JSON complaint analysis, appending validation feedback on retry."""
        messages: list[MessageParam] = [{"role": "user", "content": user_prompt}]
        if previous_output is not None and validation_error is not None:
            messages.append({"role": "assistant", "content": previous_output})
            messages.append(
                {
                    "role": "user",
                    "content": (
                        "Your previous response failed JSON/schema validation with the following "
                        f"error:\n{validation_error}\n\n"
                        "Return ONLY a corrected valid JSON object matching the exact schema."
                    ),
                }
            )

        try:
            response = self._client.messages.create(
                model=self._model_name,
                max_tokens=1024,
                temperature=0.0,
                system=system_prompt,
                messages=messages,
            )
        except anthropic.APITimeoutError as exc:
            raise LLMTimeoutError("LLM provider timed out during analysis.") from exc
        except anthropic.AuthenticationError as exc:
            raise LLMAuthError("Invalid Anthropic API key.") from exc
        except anthropic.RateLimitError as exc:
            safe = redact_sensitive_text(str(exc))
            raise LLMRateLimitError(
                f"Anthropic billing/quota or rate limit error: {safe}"
            ) from exc
        except (anthropic.NotFoundError, anthropic.BadRequestError) as exc:
            safe = redact_sensitive_text(str(exc))
            raise LLMModelNotFoundError(
                f"Wrong model name or invalid request ({self._model_name}): {safe}"
            ) from exc
        except anthropic.APIError as exc:
            safe = redact_sensitive_text(str(exc))
            raise LLMError(f"Anthropic API request failed: {safe}") from exc

        text_blocks = [
            str(getattr(block, "text", ""))
            for block in getattr(response, "content", [])
            if getattr(block, "type", None) == "text"
        ]
        raw_text = "\n".join(part for part in text_blocks if part).strip()
        if not raw_text:
            raise LLMError("LLM provider returned an empty response.")

        return LLMCompletionResult(
            raw_text=raw_text,
            model_name=f"anthropic:{self._model_name}",
        )
