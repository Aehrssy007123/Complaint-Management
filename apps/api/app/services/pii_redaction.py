"""Optional transcript PII redaction before sending text to external LLM providers."""

from __future__ import annotations

import re

# Matches international (+91 ...) and Indian 10-digit mobile / landline numbers with spaces/hyphens.
_PHONE_NUMBER_RE = re.compile(
    r"(?<!\d)(?:\+?91[\s\-]?)?[6-9]\d{4}[\s\-]?\d{5}(?!\d)"
    r"|(?<!\d)\+\d{1,3}[\s\-]?\d{6,12}(?!\d)"
)


def redact_phone_numbers(text: str) -> str:
    """Replace phone number sequences in transcripts with `[PHONE_REDACTED]`."""
    return _PHONE_NUMBER_RE.sub("[PHONE_REDACTED]", text)
