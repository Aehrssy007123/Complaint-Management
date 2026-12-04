"""STT adapter factory selected via STT_PROVIDER."""

from __future__ import annotations

from app.adapters.stt.base import (
    SilentOrUnintelligibleAudioError,
    STTAdapter,
    STTError,
    STTResult,
    STTTimeoutError,
    TranscriptSegment,
    UnsupportedLanguageError,
)
from app.adapters.stt.faster_whisper import FasterWhisperSTTAdapter
from app.adapters.stt.openai_whisper import OpenAIWhisperSTTAdapter
from app.core.config import Settings


def create_stt_adapter(settings: Settings) -> STTAdapter:
    """Instantiate the configured STT provider from centralized Settings."""
    if settings.STT_PROVIDER == "faster_whisper":
        return FasterWhisperSTTAdapter(
            model_size=settings.WHISPER_MODEL,
            compute_type=settings.WHISPER_COMPUTE_TYPE,
        )
    if settings.STT_PROVIDER == "openai_whisper":
        return OpenAIWhisperSTTAdapter(
            api_key=settings.OPENAI_API_KEY,
            model_name=settings.WHISPER_MODEL,
        )
    raise STTError(f"Unsupported STT_PROVIDER: {settings.STT_PROVIDER}")


__all__ = [
    "FasterWhisperSTTAdapter",
    "OpenAIWhisperSTTAdapter",
    "STTAdapter",
    "STTError",
    "STTResult",
    "STTTimeoutError",
    "SilentOrUnintelligibleAudioError",
    "TranscriptSegment",
    "UnsupportedLanguageError",
    "create_stt_adapter",
]
