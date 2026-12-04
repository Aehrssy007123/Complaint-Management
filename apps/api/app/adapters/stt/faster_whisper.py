"""Local faster-whisper STT adapter ensuring raw audio never leaves the server."""

from __future__ import annotations

import logging
import tempfile
import wave
from pathlib import Path
from typing import Any, cast

import numpy as np

from app.adapters.stt.base import (
    SilentOrUnintelligibleAudioError,
    STTAdapter,
    STTError,
    STTResult,
    TranscriptSegment,
    normalize_detected_language,
)

TARGET_SAMPLE_RATE = 16000
logger = logging.getLogger(__name__)


def _resample_linear(audio: np.ndarray, orig_rate: int, target_rate: int) -> np.ndarray:
    """Resample 1-D float32 mono waveform to `target_rate` using linear interpolation."""
    if orig_rate == target_rate or audio.size == 0:
        return audio
    duration = audio.shape[0] / float(orig_rate)
    target_len = max(1, round(duration * target_rate))
    x_old = np.linspace(0.0, 1.0, num=audio.shape[0], endpoint=False)
    x_new = np.linspace(0.0, 1.0, num=target_len, endpoint=False)
    resampled = np.interp(x_new, x_old, audio).astype(np.float32)
    return cast(np.ndarray, resampled)


def _decode_audio_to_16k_mono(audio_path: Path) -> np.ndarray | str:
    """Decode audio file to 16kHz mono float32 ndarray (avoids PyAV 19 metadata_errors bug)."""
    if audio_path.suffix.lower() == ".wav":
        try:
            with wave.open(str(audio_path), "rb") as wf:
                channels = wf.getnchannels()
                sampwidth = wf.getsampwidth()
                rate = wf.getframerate()
                raw = wf.readframes(wf.getnframes())
            if sampwidth == 2 and raw:
                samples = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
                if channels > 1:
                    samples = samples.reshape(-1, channels).mean(axis=1)
                return _resample_linear(samples, rate, TARGET_SAMPLE_RATE)
        except Exception as exc:
            logger.debug("WAV decode fallback to PyAV for %s: %s", audio_path, exc)

    try:
        import av

        resampler = av.AudioResampler(format="flt", layout="mono", rate=TARGET_SAMPLE_RATE)
        chunks: list[np.ndarray] = []
        with av.open(str(audio_path), mode="r") as container:
            for frame in container.decode(audio=0):
                for resampled in resampler.resample(frame):
                    arr = cast(np.ndarray, resampled.to_ndarray().reshape(-1).astype(np.float32))
                    if arr.size:
                        chunks.append(arr)
        if chunks:
            return cast(np.ndarray, np.concatenate(chunks))
    except Exception as exc:
        logger.debug("PyAV decode fallback to path for %s: %s", audio_path, exc)

    return str(audio_path)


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
            audio_input = _decode_audio_to_16k_mono(tmp_path)
            raw_segments, info = model.transcribe(
                audio_input,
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
                    audio_input,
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
