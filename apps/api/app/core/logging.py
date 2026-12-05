"""Structured logging configuration with PII/secret redaction safeguards."""

from __future__ import annotations

import logging
import re

_PHONE_PATTERN = re.compile(r"(?<!\d)(?:\+?\d[\d\s\-]{7,13}\d)(?!\d)")
_SECRET_PATTERN = re.compile(
    r"(?i)(sk-[a-z0-9\-_]{8,}|AIza[a-z0-9\-_]{10,}|key=[a-z0-9\-_]{10,}"
    r"|bearer\s+[a-z0-9\-_.=]+|fernet:[a-z0-9\-_=]+)"
)


def redact_sensitive_text(message: str) -> str:
    """Mask phone-like digit sequences and API token patterns from log lines."""
    masked = _SECRET_PATTERN.sub("[REDACTED_SECRET]", message)
    return _PHONE_PATTERN.sub("[REDACTED_PHONE]", masked)


class SensitiveDataFilter(logging.Filter):
    """Logging filter that ensures PII and secret patterns are redacted."""

    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.msg, str):
            record.msg = redact_sensitive_text(record.msg)
        if record.args:
            if isinstance(record.args, dict):
                record.args = {
                    k: redact_sensitive_text(v) if isinstance(v, str) else v
                    for k, v in record.args.items()
                }
            elif isinstance(record.args, tuple):
                record.args = tuple(
                    redact_sensitive_text(v) if isinstance(v, str) else v
                    for v in record.args
                )
        return True


def configure_logging(level: str = "INFO") -> None:
    """Configure root logger with consistent formatting and sensitive data filtering."""
    root_logger = logging.getLogger()
    root_logger.setLevel(getattr(logging, level.upper(), logging.INFO))

    if not root_logger.handlers:
        handler = logging.StreamHandler()
        formatter = logging.Formatter(
            fmt="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
            datefmt="%Y-%m-%dT%H:%M:%S%z",
        )
        handler.setFormatter(formatter)
        handler.addFilter(SensitiveDataFilter())
        root_logger.addHandler(handler)
    else:
        for existing_handler in root_logger.handlers:
            existing_handler.addFilter(SensitiveDataFilter())
