"""Google Gemini LLM adapter using the Gemini REST API over httpx."""

from __future__ import annotations

import logging
from typing import Any

import httpx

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

_GEMINI_BASE_URL = "https://generativelanguage.googleapis.com/v1beta/models"
logger = logging.getLogger(__name__)


class GeminiLLMAdapter(LLMAdapter):
    """Calls Gemini `generateContent` with JSON mode using `LLM_MODEL` from configuration."""

    def __init__(
        self,
        *,
        api_key: str,
        model_name: str,
        timeout_seconds: int = 60,
        client: Any | None = None,
    ) -> None:
        self._api_key = api_key
        self._model_name = model_name.removeprefix("models/").strip()
        self._timeout_seconds = float(timeout_seconds)
        self._client = client

    def _extract_error_message(self, response: Any) -> str:
        try:
            body = response.json()
            if isinstance(body, dict):
                err = body.get("error")
                if isinstance(err, dict) and err.get("message"):
                    return redact_sensitive_text(str(err["message"]))
        except (ValueError, TypeError) as exc:
            logger.debug("Gemini error response was not JSON: %s", exc)
        text = getattr(response, "text", "") or f"HTTP {getattr(response, 'status_code', 'error')}"
        return redact_sensitive_text(str(text)[:300])

    def generate_json(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        previous_output: str | None = None,
        validation_error: str | None = None,
    ) -> LLMCompletionResult:
        """Request JSON complaint analysis, appending validation feedback on retry."""
        contents: list[dict[str, Any]] = [
            {"role": "user", "parts": [{"text": user_prompt}]},
        ]
        if previous_output is not None and validation_error is not None:
            contents.append({"role": "model", "parts": [{"text": previous_output}]})
            contents.append(
                {
                    "role": "user",
                    "parts": [
                        {
                            "text": (
                                "Your previous response failed JSON/schema validation with the "
                                f"following error:\n{validation_error}\n\n"
                                "Return ONLY a corrected valid JSON object matching the exact "
                                "schema."
                            )
                        }
                    ],
                }
            )

        url = f"{_GEMINI_BASE_URL}/{self._model_name}:generateContent"
        payload: dict[str, Any] = {
            "system_instruction": {"parts": [{"text": system_prompt}]},
            "contents": contents,
            "generationConfig": {
                "temperature": 0.0,
                "responseMimeType": "application/json",
            },
        }
        headers = {
            "Content-Type": "application/json",
            "x-goog-api-key": self._api_key,
        }

        try:
            if self._client is not None:
                response = self._client.post(url, json=payload, headers=headers)
            else:
                with httpx.Client(timeout=self._timeout_seconds) as client:
                    response = client.post(url, json=payload, headers=headers)
        except httpx.TimeoutException as exc:
            raise LLMTimeoutError("LLM provider timed out during analysis.") from exc
        except httpx.HTTPError as exc:
            safe = redact_sensitive_text(str(exc))
            raise LLMError(f"Gemini API request failed: {safe}") from exc

        status_code = int(getattr(response, "status_code", 500))
        if status_code in {401, 403}:
            raise LLMAuthError("Invalid Gemini API key.")
        if status_code == 429:
            safe = self._extract_error_message(response)
            raise LLMRateLimitError(f"Gemini quota or rate limit error: {safe}")
        if status_code == 404:
            safe = self._extract_error_message(response)
            raise LLMModelNotFoundError(
                f"Wrong model name or unavailable Gemini model ({self._model_name}): {safe}"
            )
        if status_code == 400:
            safe = self._extract_error_message(response)
            if "model" in safe.lower() or "not found" in safe.lower():
                raise LLMModelNotFoundError(
                    f"Wrong model name or invalid request ({self._model_name}): {safe}"
                )
            raise LLMError(f"Gemini API bad request: {safe}")
        if status_code >= 400:
            safe = self._extract_error_message(response)
            raise LLMError(f"Gemini API request failed ({status_code}): {safe}")

        try:
            data = response.json()
        except Exception as exc:
            raise LLMError("Gemini API returned non-JSON HTTP response.") from exc

        candidates = data.get("candidates") if isinstance(data, dict) else None
        if not isinstance(candidates, list) or not candidates:
            raise LLMError("LLM provider returned no completion candidates.")

        first = candidates[0] if isinstance(candidates[0], dict) else {}
        raw_content = first.get("content")
        content = raw_content if isinstance(raw_content, dict) else {}
        raw_parts = content.get("parts")
        parts = raw_parts if isinstance(raw_parts, list) else []
        raw_text = "".join(
            str(part.get("text", "")) for part in parts if isinstance(part, dict)
        ).strip()
        if not raw_text:
            raise LLMError("LLM provider returned an empty response.")

        return LLMCompletionResult(
            raw_text=raw_text,
            model_name=f"gemini:{self._model_name}",
        )
