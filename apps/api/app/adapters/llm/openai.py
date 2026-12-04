"""OpenAI LLM adapter using the official OpenAI SDK."""

from __future__ import annotations

from typing import Any

import openai
from openai.types.chat import ChatCompletionMessageParam

from app.adapters.llm.base import LLMAdapter, LLMCompletionResult, LLMError, LLMTimeoutError


class OpenAILLMAdapter(LLMAdapter):
    """Calls OpenAI Chat Completions API using `LLM_MODEL` from configuration."""

    def __init__(
        self,
        *,
        api_key: str,
        model_name: str,
        client: Any | None = None,
    ) -> None:
        self._model_name = model_name
        self._client = client or openai.OpenAI(api_key=api_key, timeout=60.0)

    def generate_json(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        previous_output: str | None = None,
        validation_error: str | None = None,
    ) -> LLMCompletionResult:
        """Request JSON complaint analysis, appending validation feedback on retry."""
        messages: list[ChatCompletionMessageParam] = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ]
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
            response = self._client.chat.completions.create(
                model=self._model_name,
                temperature=0.0,
                response_format={"type": "json_object"},
                messages=messages,
            )
        except openai.APITimeoutError as exc:
            raise LLMTimeoutError("LLM provider timed out during analysis.") from exc
        except openai.APIError as exc:
            raise LLMError("LLM provider request failed.") from exc

        choices = getattr(response, "choices", []) or []
        if not choices:
            raise LLMError("LLM provider returned no completion choices.")
        content = getattr(getattr(choices[0], "message", None), "content", None)
        raw_text = str(content or "").strip()
        if not raw_text:
            raise LLMError("LLM provider returned an empty response.")

        return LLMCompletionResult(
            raw_text=raw_text,
            model_name=f"openai:{self._model_name}",
        )
