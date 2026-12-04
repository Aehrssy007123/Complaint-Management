"""Local faster-whisper STT adapter ensuring raw audio never leaves the server."""

from __future__ import annotations

import tempfile
from pathlib import Path
from typing import Any

from app.adapters.stt.base import (
    SilentOrUnintelligibleAudioError,
    STTAdapter,
    STTError,
    STTResult,
    TranscriptSegment,
    normalize_detected_language,
)


class FasterWhisperSTTAdapter(STTAdapter):
    """Runs faster-whisper locally with Silero VAD and optional local English translation."""

    def __init__(self, *, model_size: str, compute_type: str) -> None:
        self._model_size = model_size
        self._compute_type = compute_type
        self._model: Any = None

    def _get_model(self) -> Any:
        if self._model is None:
            from faster_whisper import WhisperModel

            self._model = WhisperModel(
                self._model_size,
                device="cpu",
                compute_type=self._compute_type,
            )
        return self._model

    def transcribe(self, audio_bytes: bytes, filename: str) -> STTResult:
        """Write decrypted bytes to an ephemeral temp file, run VAD+STT, and clean up."""
        suffix = Path(filename).suffix or ".wav"
        tmp_path: Path | None = None
        try:
            with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as handle:
                handle.write(audio_bytes)
                tmp_path = Path(handle.name)

            model = self._get_model()
            raw_segments, info = model.transcribe(
                str(tmp_path),
                vad_filter=True,
                beam_size=5,
            )

            segments: list[TranscriptSegment] = []
            text_parts: list[str] = []
            for seg in raw_segments:
                cleaned = str(seg.text).strip()
                if cleaned:
                    segments.append(
                        TranscriptSegment(start=float(seg.start), end=float(seg.end), text=cleaned)
                    )
                    text_parts.append(cleaned)

            transcript = " ".join(text_parts).strip()
            if not segments or not transcript:
                raise SilentOrUnintelligibleAudioError(
                    "Audio recording is silent or contains no intelligible speech."
                )

            raw_lang = str(getattr(info, "language", "en") or "en")
            language = normalize_detected_language(raw_lang, transcript)

            if language == "English":
                transcript_en = transcript
            else:
                en_segments, _ = model.transcribe(
                    str(tmp_path),
                    task="translate",
                    vad_filter=True,
                    beam_size=5,
                )
                en_parts = [str(s.text).strip() for s in en_segments if str(s.text).strip()]
                transcript_en = " ".join(en_parts).strip() or transcript

            return STTResult(
                transcript=transcript,
                transcript_en=transcript_en,
                segments=segments,
                language=language,
                model_name=f"faster-whisper:{self._model_size}",
            )
        except STTError:
            raise
        except Exception as exc:
            raise STTError("Speech-to-text transcription failed.") from exc
        finally:
            if tmp_path is not None and tmp_path.exists():
                tmp_path.unlink(missing_ok=True)
