"""Versioned prompt template loader for complaint analysis."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

PROMPTS_DIR = Path(__file__).resolve().parent
PROMPT_DELIMITER = "---USER_PROMPT---"


class PromptLoadError(RuntimeError):
    """Raised when the configured PROMPT_VERSION file is missing or malformed."""


@dataclass(frozen=True)
class RenderedPrompt:
    """Rendered system and user prompts for a specific prompt version."""

    version: str
    system_prompt: str
    user_prompt: str


def load_and_render_prompt(
    *,
    prompt_version: str,
    product_catalog_text: str,
    detected_language: str,
    transcript_en: str,
) -> RenderedPrompt:
    """Load `complaint_analysis.<version>.md` and substitute runtime placeholders."""
    prompt_file = PROMPTS_DIR / f"complaint_analysis.{prompt_version}.md"
    if not prompt_file.is_file():
        raise PromptLoadError(f"Prompt file not found for version '{prompt_version}'.")

    raw = prompt_file.read_text(encoding="utf-8")
    if PROMPT_DELIMITER not in raw:
        raise PromptLoadError(
            f"Prompt file '{prompt_file.name}' is missing '{PROMPT_DELIMITER}' separator."
        )

    system_tpl, user_tpl = raw.split(PROMPT_DELIMITER, 1)
    replacements = {
        "{{PRODUCT_CATALOG}}": product_catalog_text,
        "{{DETECTED_LANGUAGE}}": detected_language,
        "{{TRANSCRIPT}}": transcript_en,
    }
    system_prompt = system_tpl
    user_prompt = user_tpl
    for placeholder, value in replacements.items():
        system_prompt = system_prompt.replace(placeholder, value)
        user_prompt = user_prompt.replace(placeholder, value)

    return RenderedPrompt(
        version=prompt_version,
        system_prompt=system_prompt.strip(),
        user_prompt=user_prompt.strip(),
    )
