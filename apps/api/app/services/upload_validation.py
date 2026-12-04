"""Audio upload validation: size limits, MIME allow-list, and magic-byte inspection."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from fastapi import HTTPException, status

ALLOWED_EXTENSIONS: dict[str, set[str]] = {
    "wav": {"audio/wav", "audio/x-wav", "audio/wave", "audio/vnd.wave"},
    "mp3": {"audio/mpeg", "audio/mp3"},
    "m4a": {"audio/mp4", "audio/m4a", "audio/x-m4a", "video/mp4"},
    "ogg": {"audio/ogg", "application/ogg", "audio/opus"},
    "webm": {"audio/webm", "video/webm"},
    "flac": {"audio/flac", "audio/x-flac"},
}

CANONICAL_MIME_BY_FORMAT: dict[str, str] = {
    "wav": "audio/wav",
    "mp3": "audio/mpeg",
    "m4a": "audio/mp4",
    "ogg": "audio/ogg",
    "webm": "audio/webm",
    "flac": "audio/flac",
}


@dataclass(frozen=True)
class ValidatedAudioUpload:
    """Sanitized metadata and bytes for a verified audio upload."""

    filename: str
    detected_format: str
    mime_type: str
    raw_bytes: bytes


def detect_audio_format_from_magic(data: bytes) -> str | None:
    """Inspect leading header bytes to identify supported audio container formats."""
    if len(data) < 12:
        return None

    # WAV: RIFF....WAVE
    if data[:4] == b"RIFF" and data[8:12] == b"WAVE":
        return "wav"
    # FLAC: fLaC
    if data[:4] == b"fLaC":
        return "flac"
    # OGG: OggS
    if data[:4] == b"OggS":
        return "ogg"
    # WebM / EBML: 1A 45 DF A3
    if data[:4] == b"\x1a\x45\xdf\xa3":
        return "webm"
    # MP4 / M4A: ....ftyp
    if data[4:8] == b"ftyp":
        return "m4a"
    # MP3: ID3 tag or MPEG frame sync (11 set bits: 0xFF followed by 0xE0..0xFF)
    if data[:3] == b"ID3" or (data[0] == 0xFF and (data[1] & 0xE0) == 0xE0):
        return "mp3"

    return None


def validate_audio_upload(
    *,
    raw_bytes: bytes,
    filename: str | None,
    content_type: str | None,
    max_upload_bytes: int,
) -> ValidatedAudioUpload:
    """Validate audio payload size, declared MIME type, and actual magic bytes."""
    if not raw_bytes:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded audio file is empty.",
        )

    if len(raw_bytes) > max_upload_bytes:
        max_mb = max_upload_bytes // (1024 * 1024)
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"Audio file exceeds the maximum allowed size of {max_mb} MB.",
        )

    detected_format = detect_audio_format_from_magic(raw_bytes)
    if detected_format is None:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail=(
                "Unsupported or unrecognized audio file format. "
                "Allowed: wav, mp3, m4a, ogg, webm, flac."
            ),
        )

    normalized_ct = (content_type or "").split(";")[0].strip().lower()
    allowed_mimes = ALLOWED_EXTENSIONS[detected_format]
    # Reject explicitly mismatched non-octet-stream MIME types (e.g. text/html pretending audio)
    if (
        normalized_ct
        and normalized_ct != "application/octet-stream"
        and normalized_ct not in allowed_mimes
    ):
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail=(
                f"Content-Type '{normalized_ct}' does not match "
                f"detected audio format '{detected_format}'."
            ),
        )

    safe_name = Path(filename or f"recording.{detected_format}").name
    if not safe_name:
        safe_name = f"recording.{detected_format}"

    return ValidatedAudioUpload(
        filename=safe_name,
        detected_format=detected_format,
        mime_type=CANONICAL_MIME_BY_FORMAT[detected_format],
        raw_bytes=raw_bytes,
    )
