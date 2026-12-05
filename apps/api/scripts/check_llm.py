"""CLI health check verifying the configured LLM provider, model, and API key."""

from __future__ import annotations

import sys

from app.adapters.llm import (
    LLMAdapter,
    LLMAuthError,
    LLMError,
    LLMModelNotFoundError,
    LLMRateLimitError,
    LLMTimeoutError,
    create_llm_adapter,
)
from app.core.config import ConfigurationError, Settings, get_settings
from app.core.logging import redact_sensitive_text


def run_llm_check(
    settings: Settings | None = None,
    adapter: LLMAdapter | None = None,
) -> tuple[bool, str]:
    """Send one minimal JSON probe to the configured LLM and return (ok, safe_message)."""
    try:
        resolved_settings = settings or get_settings()
    except ConfigurationError as exc:
        return False, redact_sensitive_text(str(exc))

    if resolved_settings.LLM_PROVIDER != "mock":
        if resolved_settings.LLM_MODEL.strip().lower() == "set-me":
            return False, "Configuration error: LLM_MODEL is still set to 'set-me' in .env."

        key_by_provider = {
            "openai": resolved_settings.OPENAI_API_KEY,
            "anthropic": resolved_settings.ANTHROPIC_API_KEY,
            "gemini": resolved_settings.GEMINI_API_KEY,
        }
        active_key = key_by_provider.get(resolved_settings.LLM_PROVIDER, "")
        if "replace-me" in active_key.lower() or "generate_me" in active_key.lower():
            return (
                False,
                f"Configuration error: API key for {resolved_settings.LLM_PROVIDER} "
                "still contains a placeholder value.",
            )

    llm = adapter or create_llm_adapter(resolved_settings)
    try:
        llm.generate_json(
            system_prompt='Reply with a valid JSON object: {"status": "ok"}',
            user_prompt="ping",
        )
        return True, "LLM OK"
    except (
        LLMAuthError,
        LLMRateLimitError,
        LLMModelNotFoundError,
        LLMTimeoutError,
        LLMError,
    ) as exc:
        return False, redact_sensitive_text(str(exc))


def main() -> int:
    """CLI entrypoint for `make check-llm`."""
    ok, message = run_llm_check()
    print(message)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
