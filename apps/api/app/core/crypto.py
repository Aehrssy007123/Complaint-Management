"""Cryptographic primitives for database PII (MultiFernet) and audio at rest (AES-256-GCM)."""

from __future__ import annotations

import base64
import binascii
import math
import os
import struct
from collections.abc import Callable
from dataclasses import dataclass

from cryptography.fernet import Fernet, InvalidToken, MultiFernet
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

AUDIO_MAGIC = b"SHP_ENC1"
AUDIO_HEADER_FORMAT = ">8sIQ"
AUDIO_HEADER_SIZE = struct.calcsize(AUDIO_HEADER_FORMAT)
DEFAULT_AUDIO_CHUNK_SIZE = 64 * 1024  # 64 KiB plaintext per authenticated chunk
GCM_NONCE_SIZE = 12
GCM_TAG_SIZE = 16


class CryptoError(ValueError):
    """Raised when encryption key configuration or ciphertext authentication fails."""


@dataclass(frozen=True)
class AudioEncryptionHeader:
    """Metadata header prepended to chunked AES-256-GCM encrypted audio blobs."""

    chunk_size: int
    plaintext_size: int

    @property
    def total_chunks(self) -> int:
        if self.plaintext_size == 0:
            return 0
        return math.ceil(self.plaintext_size / self.chunk_size)

    def encrypted_chunk_span(self, chunk_index: int) -> tuple[int, int]:
        """Return (byte_offset, byte_length) in the encrypted blob for `chunk_index`."""
        if chunk_index < 0 or chunk_index >= self.total_chunks:
            raise CryptoError(f"Chunk index {chunk_index} out of range.")
        full_enc_chunk = GCM_NONCE_SIZE + self.chunk_size + GCM_TAG_SIZE
        offset = AUDIO_HEADER_SIZE + chunk_index * full_enc_chunk
        if chunk_index < self.total_chunks - 1:
            return offset, full_enc_chunk
        remainder = self.plaintext_size - chunk_index * self.chunk_size
        return offset, GCM_NONCE_SIZE + remainder + GCM_TAG_SIZE


def build_multi_fernet(keys: list[str]) -> MultiFernet:
    """Construct a MultiFernet instance from ordered base64 Fernet keys."""
    if not keys:
        raise CryptoError("At least one DATA_ENCRYPTION_KEYS entry is required.")
    try:
        fernets = [Fernet(k.encode("utf-8")) for k in keys]
    except (ValueError, TypeError) as exc:
        raise CryptoError("Invalid Fernet key in DATA_ENCRYPTION_KEYS.") from exc
    return MultiFernet(fernets)


def encrypt_text(plaintext: str, keys: list[str]) -> str:
    """Encrypt UTF-8 text using the primary (first) key in `keys`."""
    mf = build_multi_fernet(keys)
    return mf.encrypt(plaintext.encode("utf-8")).decode("utf-8")


def decrypt_text(ciphertext: str, keys: list[str]) -> str:
    """Decrypt MultiFernet token using any configured key in `keys`."""
    mf = build_multi_fernet(keys)
    try:
        return mf.decrypt(ciphertext.encode("utf-8")).decode("utf-8")
    except InvalidToken as exc:
        raise CryptoError("Failed to decrypt or authenticate database text column.") from exc


def rotate_text_token(ciphertext: str, keys: list[str]) -> str:
    """Re-encrypt an existing MultiFernet token under the current primary key."""
    mf = build_multi_fernet(keys)
    try:
        return mf.rotate(ciphertext.encode("utf-8")).decode("utf-8")
    except InvalidToken as exc:
        raise CryptoError("Failed to rotate ciphertext token.") from exc


def decode_audio_key(encoded_key: str) -> bytes:
    """Decode a base64-encoded 256-bit (32-byte) AES-GCM key."""
    raw = encoded_key.strip().encode("utf-8")
    for decoder in (base64.urlsafe_b64decode, base64.b64decode):
        try:
            key = decoder(raw)
            if len(key) == 32:
                return key
        except (binascii.Error, ValueError):
            continue
    raise CryptoError("AUDIO_ENCRYPTION_KEY must decode to exactly 32 bytes (256 bits).")


def _chunk_aad(chunk_index: int, plaintext_size: int) -> bytes:
    return struct.pack(AUDIO_HEADER_FORMAT, AUDIO_MAGIC, chunk_index, plaintext_size)


def encrypt_audio_bytes(
    plaintext: bytes,
    encoded_key: str,
    chunk_size: int = DEFAULT_AUDIO_CHUNK_SIZE,
) -> bytes:
    """Encrypt raw audio bytes with chunked AES-256-GCM for seekable at-rest storage."""
    if chunk_size <= 0:
        raise CryptoError("chunk_size must be positive.")

    key = decode_audio_key(encoded_key)
    aesgcm = AESGCM(key)
    plaintext_size = len(plaintext)
    header = struct.pack(AUDIO_HEADER_FORMAT, AUDIO_MAGIC, chunk_size, plaintext_size)
    parts: list[bytes] = [header]

    total_chunks = math.ceil(plaintext_size / chunk_size) if plaintext_size else 0
    for idx in range(total_chunks):
        start = idx * chunk_size
        chunk = plaintext[start : start + chunk_size]
        nonce = os.urandom(GCM_NONCE_SIZE)
        encrypted_chunk = aesgcm.encrypt(nonce, chunk, _chunk_aad(idx, plaintext_size))
        parts.append(nonce)
        parts.append(encrypted_chunk)

    return b"".join(parts)


def parse_audio_header(header_bytes: bytes) -> AudioEncryptionHeader:
    """Parse and validate the 20-byte audio encryption header."""
    if len(header_bytes) < AUDIO_HEADER_SIZE:
        raise CryptoError("Encrypted audio blob is truncated (missing header).")
    magic, chunk_size, plaintext_size = struct.unpack(
        AUDIO_HEADER_FORMAT,
        header_bytes[:AUDIO_HEADER_SIZE],
    )
    if magic != AUDIO_MAGIC or chunk_size == 0:
        raise CryptoError("Unrecognized encrypted audio format header.")
    return AudioEncryptionHeader(chunk_size=chunk_size, plaintext_size=plaintext_size)


def decrypt_audio_range(
    read_slice: Callable[[int, int], bytes],
    header: AudioEncryptionHeader,
    start: int,
    end: int,
    encoded_key: str,
) -> bytes:
    """Decrypt an inclusive plaintext byte range `[start, end]` using minimal chunk reads."""
    if header.plaintext_size == 0:
        return b""
    if start < 0 or end < start or end >= header.plaintext_size:
        raise CryptoError(
            f"Invalid plaintext range [{start}, {end}] for size {header.plaintext_size}."
        )

    key = decode_audio_key(encoded_key)
    aesgcm = AESGCM(key)

    first_chunk = start // header.chunk_size
    last_chunk = end // header.chunk_size
    plaintext_parts: list[bytes] = []

    for idx in range(first_chunk, last_chunk + 1):
        offset, length = header.encrypted_chunk_span(idx)
        blob = read_slice(offset, length)
        if len(blob) != length:
            raise CryptoError("Encrypted audio chunk is truncated.")
        nonce = blob[:GCM_NONCE_SIZE]
        ciphertext = blob[GCM_NONCE_SIZE:]
        try:
            chunk_plain = aesgcm.decrypt(
                nonce,
                ciphertext,
                _chunk_aad(idx, header.plaintext_size),
            )
        except Exception as exc:
            raise CryptoError("Audio ciphertext failed AES-GCM authentication.") from exc

        chunk_start_global = idx * header.chunk_size
        slice_start = max(0, start - chunk_start_global)
        slice_end = min(len(chunk_plain), end - chunk_start_global + 1)
        plaintext_parts.append(chunk_plain[slice_start:slice_end])

    return b"".join(plaintext_parts)


def decrypt_audio_bytes(encrypted_blob: bytes, encoded_key: str) -> bytes:
    """Decrypt a full encrypted audio blob into raw audio bytes."""
    header = parse_audio_header(encrypted_blob[:AUDIO_HEADER_SIZE])
    if header.plaintext_size == 0:
        return b""

    def _slice(offset: int, length: int) -> bytes:
        return encrypted_blob[offset : offset + length]

    return decrypt_audio_range(_slice, header, 0, header.plaintext_size - 1, encoded_key)
