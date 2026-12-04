"""Abstract Speech-to-Text (STT) adapter interface and domain error types."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass

SUPPORTED_WHISPER_LANG_CODES = {"en", "hi", "mr"}


class STTError(RuntimeError):
    """Base error raised by Speech-to-Text adapters with a safe user-facing message."""


class SilentOrUnintelligibleAudioError(STTError):
    """Raised when VAD/STT detects no usable speech in the recording."""


class UnsupportedLanguageError(STTError):
    """Raised when the detected spoken language is outside English/Hindi/Marathi/Hinglish."""


class STTTimeoutError(STTError):
    """Raised when transcription exceeds configured timeout."""


@dataclass(frozen=True)
class TranscriptSegment:
    """Single timestamped speech segment."""

    start: float
    end: float
    text: str

    def to_dict(self) -> dict[str, float | str]:
        """Serialize segment to JSON-compatible dict for JSONB storage."""
        return {"start": round(self.start, 2), "end": round(self.end, 2), "text": self.text}


@dataclass(frozen=True)
class STTResult:
    """Normalized transcription output returned by any STT adapter."""

    transcript: str
    transcript_en: str
    segments: list[TranscriptSegment]
    language: str
    model_name: str


def normalize_detected_language(raw_code: str, transcript_text: str) -> str:
    """Normalize Whisper ISO code + script mixing into English, Hindi, Marathi, or Hinglish."""
    code = raw_code.strip().lower()
    if code not in SUPPORTED_WHISPER_LANG_CODES:
        raise UnsupportedLanguageError(
            f"Unsupported audio language '{raw_code}'. "
            "Supported: English, Hindi, Marathi, Hinglish."
        )

    has_devanagari = any("\u0900" <= ch <= "\u097f" for ch in transcript_text)
    latin_words = [w for w in transcript_text.split() if any("a" <= c.lower() <= "z" for c in w)]

    if code == "hi" and len(latin_words) >= 2 and has_devanagari:
        return "Hinglish"
    if code == "en":
        return "English"
    if code == "hi":
        return "Hindi"
    return "Marathi"


class STTAdapter(ABC):
    """Abstract speech-to-text provider selected via STT_PROVIDER."""

    @abstractmethod
    def transcribe(self, audio_bytes: bytes, filename: str) -> STTResult:
        """Transcribe audio bytes into timestamped segments, language, and English text."""
