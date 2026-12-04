"""SQLAlchemy custom column types."""

from __future__ import annotations

from collections.abc import Callable

from sqlalchemy import Text
from sqlalchemy.engine import Dialect
from sqlalchemy.types import TypeDecorator

from app.core.config import get_settings
from app.core.crypto import decrypt_text, encrypt_text


class EncryptedText(TypeDecorator[str]):
    """Transparently encrypts and decrypts text columns using MultiFernet."""

    impl = Text
    cache_ok = True

    def __init__(self, keys_provider: Callable[[], list[str]] | None = None) -> None:
        super().__init__()
        self._keys_provider = keys_provider or (lambda: get_settings().data_encryption_key_list)

    def process_bind_param(self, value: str | None, dialect: Dialect) -> str | None:
        """Encrypt plaintext string before writing to PostgreSQL."""
        if value is None:
            return None
        return encrypt_text(value, self._keys_provider())

    def process_result_value(self, value: str | None, dialect: Dialect) -> str | None:
        """Decrypt MultiFernet token after reading from PostgreSQL."""
        if value is None:
            return None
        return decrypt_text(value, self._keys_provider())
