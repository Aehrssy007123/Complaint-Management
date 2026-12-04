"""Unit tests for MultiFernet DB encryption, key rotation, and AES-256-GCM audio crypto."""

from __future__ import annotations

import base64
import os

import pytest
from app.core.crypto import (
    AUDIO_HEADER_SIZE,
    CryptoError,
    decrypt_audio_bytes,
    decrypt_audio_range,
    decrypt_text,
    encrypt_audio_bytes,
    encrypt_text,
    parse_audio_header,
    rotate_text_token,
)
from app.db.types import EncryptedText
from cryptography.fernet import Fernet
from sqlalchemy.dialects import postgresql


def test_multifernet_text_roundtrip_and_key_rotation() -> None:
    """Encrypted text decrypts with old+new keylist and rotates cleanly to the new primary key."""
    old_key = Fernet.generate_key().decode("utf-8")
    new_key = Fernet.generate_key().decode("utf-8")

    plaintext = "माझे GBRU युनिट तीन दिवसांपासून काम करत नाही — Ramesh (+91 9876543210)"
    ciphertext = encrypt_text(plaintext, [old_key])
    assert ciphertext != plaintext
    assert "GBRU" not in ciphertext

    assert decrypt_text(ciphertext, [new_key, old_key]) == plaintext

    rotated = rotate_text_token(ciphertext, [new_key, old_key])
    assert decrypt_text(rotated, [new_key]) == plaintext

    with pytest.raises(CryptoError):
        decrypt_text(ciphertext, [new_key])


def test_encrypted_text_sqlalchemy_type_decorator() -> None:
    """EncryptedText binds ciphertext, returns plaintext, and preserves None."""
    key = Fernet.generate_key().decode("utf-8")
    col_type = EncryptedText(keys_provider=lambda: [key])
    dialect = postgresql.dialect()

    assert col_type.process_bind_param(None, dialect) is None
    assert col_type.process_result_value(None, dialect) is None

    bound = col_type.process_bind_param("Nova invoice mismatch", dialect)
    assert bound is not None
    assert bound != "Nova invoice mismatch"
    assert col_type.process_result_value(bound, dialect) == "Nova invoice mismatch"


def test_audio_aes_gcm_roundtrip_and_range_decryption() -> None:
    """Multi-chunk audio encrypts/decrypts fully and supports cross-chunk byte range reads."""
    key_b64 = base64.b64encode(os.urandom(32)).decode("utf-8")
    raw_audio = os.urandom(150_000)  # Spans 3 x 64 KiB chunks

    encrypted = encrypt_audio_bytes(raw_audio, key_b64, chunk_size=65_536)
    assert encrypted != raw_audio
    assert decrypt_audio_bytes(encrypted, key_b64) == raw_audio

    header = parse_audio_header(encrypted[:AUDIO_HEADER_SIZE])
    assert header.plaintext_size == len(raw_audio)
    assert header.total_chunks == 3

    def _slice(offset: int, length: int) -> bytes:
        return encrypted[offset : offset + length]

    # Range crossing boundary between chunk 0 (0..65535) and chunk 1 (65536..131071)
    partial = decrypt_audio_range(_slice, header, 65_500, 65_600, key_b64)
    assert partial == raw_audio[65_500:65_601]


def test_audio_aes_gcm_rejects_tampering_and_invalid_key() -> None:
    """Any ciphertext modification or wrong key size fails AES-GCM authentication."""
    key_b64 = base64.b64encode(os.urandom(32)).decode("utf-8")
    raw_audio = b"RIFF....WAVEfmt audio sample"
    encrypted = bytearray(encrypt_audio_bytes(raw_audio, key_b64))

    # Flip one bit in the ciphertext payload
    encrypted[-1] ^= 0x01
    with pytest.raises(CryptoError):
        decrypt_audio_bytes(bytes(encrypted), key_b64)

    short_key_b64 = base64.b64encode(os.urandom(16)).decode("utf-8")
    with pytest.raises(CryptoError, match="32 bytes"):
        encrypt_audio_bytes(raw_audio, short_key_b64)
