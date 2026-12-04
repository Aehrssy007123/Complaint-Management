"""OpenAI Whisper API STT adapter (alternative provider selected via STT_PROVIDER)."""

from __future__ import annotations

import httpx

from app.adapters.stt.base import (
    SilentOrUnintelligibleAudioError,
    STTAdapter,
    STTError,
    STTResult,
    STTTimeoutError,
    TranscriptSegment,
    normalize_detected_language,
)

OPENAI_AUDIO_BASE_URL = "https://api.openai.com/v1/audio"


class OpenAIWhisperSTTAdapter(STTAdapter):
    """Calls OpenAI audio transcription/translation endpoints using configured model name."""

    def __init__(
        self,
        *,
        api_key: str,
        model_name: str,
        client: httpx.Client | None = None,
    ) -> None:
        self._api_key = api_key
        self._model_name = model_name
        self._client = client or httpx.Client(timeout=120.0)

    def transcribe(self, audio_bytes: bytes, filename: str) -> STTResult:
        """Transcribe audio via OpenAI Whisper API and translate when non-English."""
        headers = {"Authorization": f"Bearer {self._api_key}"}
        try:
            resp = self._client.post(
                f"{OPENAI_AUDIO_BASE_URL}/transcriptions",
                headers=headers,
                data={
                    "model": self._model_name,
                    "response_format": "verbose_json",
                },
                files={"file": (filename, audio_bytes)},
            )
        except httpx.TimeoutException as exc:
            raise STTTimeoutError("Speech-to-text provider timed out.") from exc
        except httpx.HTTPError as exc:
            raise STTError("Speech-to-text provider request failed.") from exc

        if resp.status_code != 200:
            raise STTError(f"Speech-to-text provider returned HTTP {resp.status_code}.")

        payload = resp.json()
        transcript = str(payload.get("text", "")).strip()
        raw_segments = payload.get("segments", []) or []
        segments = [
            TranscriptSegment(
                start=float(seg.get("start", 0.0)),
                end=float(seg.get("end", 0.0)),
                text=str(seg.get("text", "")).strip(),
            )
            for seg in raw_segments
            if str(seg.get("text", "")).strip()
        ]
        if not transcript:
            raise SilentOrUnintelligibleAudioError(
                "Audio recording is silent or contains no intelligible speech."
            )
        if not segments:
            segments = [TranscriptSegment(start=0.0, end=0.0, text=transcript)]

        raw_lang = str(payload.get("language", "en") or "en")
        lang_map = {"english": "en", "hindi": "hi", "marathi": "mr"}
        lang_code = lang_map.get(raw_lang.lower(), raw_lang.lower())
        language = normalize_detected_language(lang_code, transcript)

        if language == "English":
            transcript_en = transcript
        else:
            try:
                tr_resp = self._client.post(
                    f"{OPENAI_AUDIO_BASE_URL}/translations",
                    headers=headers,
                    data={"model": self._model_name},
                    files={"file": (filename, audio_bytes)},
                )
            except httpx.TimeoutException as exc:
                raise STTTimeoutError("Speech-to-text translation timed out.") from exc
            except httpx.HTTPError as exc:
                raise STTError("Speech-to-text translation request failed.") from exc

            if tr_resp.status_code != 200:
                raise STTError(f"Speech-to-text translation returned HTTP {tr_resp.status_code}.")
            transcript_en = str(tr_resp.json().get("text", "")).strip() or transcript

        return STTResult(
            transcript=transcript,
            transcript_en=transcript_en,
            segments=segments,
            language=language,
            model_name=f"openai:{self._model_name}",
        )
