"""Unit tests for STT adapters, VAD/translation behavior, and language normalization."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import httpx
import pytest
from app.adapters.stt import (
    FasterWhisperSTTAdapter,
    OpenAIWhisperSTTAdapter,
    SilentOrUnintelligibleAudioError,
    STTTimeoutError,
    UnsupportedLanguageError,
    create_stt_adapter,
)
from app.adapters.stt.base import normalize_detected_language
from app.core.config import Settings


class _FakeWhisperModel:
    """In-memory stub simulating faster_whisper.WhisperModel."""

    def __init__(
        self,
        *,
        language: str,
        segments: list[tuple[float, float, str]],
        en_text: str,
    ) -> None:
        self.language = language
        self.segments = segments
        self.en_text = en_text
        self.calls: list[dict[str, Any]] = []

    def transcribe(
        self,
        audio_path: str,
        *,
        vad_filter: bool = False,
        beam_size: int = 5,
        task: str = "transcribe",
    ) -> tuple[list[SimpleNamespace], SimpleNamespace]:
        self.calls.append({"audio_path": audio_path, "vad_filter": vad_filter, "task": task})
        if task == "translate":
            return [SimpleNamespace(start=0.0, end=2.0, text=self.en_text)], SimpleNamespace(
                language=self.language
            )
        segs = [SimpleNamespace(start=s, end=e, text=t) for s, e, t in self.segments]
        return segs, SimpleNamespace(language=self.language)


def test_language_normalization_and_hinglish_detection() -> None:
    """English, Hindi, Marathi, and Hinglish normalize properly; unsupported languages fail."""
    assert normalize_detected_language("en", "My GBRU unit is leaking.") == "English"
    assert normalize_detected_language("mr", "माझ्या पंप कंट्रोलरमध्ये बिघाड आहे.") == "Marathi"
    assert normalize_detected_language("hi", "मेरा ऑर्डर अभी तक नहीं आया।") == "Hindi"
    assert (
        normalize_detected_language("hi", "मेरा NOVA unit delivery late है") == "Hinglish"
    )
    with pytest.raises(UnsupportedLanguageError):
        normalize_detected_language("fr", "Bonjour")


def test_faster_whisper_adapter_translates_non_english_and_uses_vad() -> None:
    """FasterWhisperSTTAdapter runs VAD and translates non-English audio locally."""
    adapter = FasterWhisperSTTAdapter(model_size="small", compute_type="int8")
    fake_model = _FakeWhisperModel(
        language="mr",
        segments=[(0.0, 2.4, "माझ्या नोव्हा मशीनचा इनव्हॉइस चुकीचा आहे.")],
        en_text="My NOVA machine invoice is incorrect.",
    )
    adapter._model = fake_model

    result = adapter.transcribe(b"RIFF....WAVEdata", "complaint.wav")
    assert result.language == "Marathi"
    assert result.transcript == "माझ्या नोव्हा मशीनचा इनव्हॉइस चुकीचा आहे."
    assert result.transcript_en == "My NOVA machine invoice is incorrect."
    assert len(result.segments) == 1
    assert result.model_name == "faster-whisper:small"
    assert all(call["vad_filter"] is True for call in fake_model.calls)
    assert [call["task"] for call in fake_model.calls] == ["transcribe", "translate"]


def test_faster_whisper_adapter_rejects_silent_audio() -> None:
    """Empty segments raise SilentOrUnintelligibleAudioError."""
    adapter = FasterWhisperSTTAdapter(model_size="tiny", compute_type="int8")
    adapter._model = _FakeWhisperModel(language="en", segments=[], en_text="")

    with pytest.raises(SilentOrUnintelligibleAudioError):
        adapter.transcribe(b"RIFF....WAVEdata", "silence.wav")


def test_openai_whisper_adapter_transcribe_and_timeout() -> None:
    """OpenAIWhisperSTTAdapter parses verbose segments and handles timeouts safely."""

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/transcriptions"):
            return httpx.Response(
                200,
                json={
                    "language": "hindi",
                    "text": "मेरा पंप काम नहीं कर रहा है",
                    "segments": [{"start": 0.0, "end": 3.1, "text": "मेरा पंप काम नहीं कर रहा है"}],
                },
            )
        if request.url.path.endswith("/translations"):
            return httpx.Response(200, json={"text": "My pump is not working"})
        return httpx.Response(404)

    adapter = OpenAIWhisperSTTAdapter(
        api_key="sk-test",
        model_name="whisper-1",
        client=httpx.Client(transport=httpx.MockTransport(handler)),
    )
    res = adapter.transcribe(b"RIFF....WAVEdata", "call.wav")
    assert res.language == "Hindi"
    assert res.transcript_en == "My pump is not working"
    assert res.model_name == "openai:whisper-1"

    def timeout_handler(_: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("timeout")

    timeout_adapter = OpenAIWhisperSTTAdapter(
        api_key="sk-test",
        model_name="whisper-1",
        client=httpx.Client(transport=httpx.MockTransport(timeout_handler)),
    )
    with pytest.raises(STTTimeoutError):
        timeout_adapter.transcribe(b"RIFF....WAVEdata", "call.wav")


def test_stt_factory_switches_via_settings() -> None:
    """create_stt_adapter selects faster_whisper or openai_whisper from env settings."""
    base = {
        "DATABASE_URL": "postgresql+psycopg://u:p@localhost:5432/db",
        "REDIS_URL": "redis://localhost:6379/0",
        "JWT_SECRET": "test-jwt-secret-at-least-32-chars-long",
        "ADMIN_SEED_EMAIL": "admin@shoption.in",
        "ADMIN_SEED_PASSWORD": "strongpassword123",
        "DATA_ENCRYPTION_KEYS": "MDEyMzQ1Njc4OWFiY2RlZjAxMjM0NTY3ODlhYmNkZWY=",
        "AUDIO_ENCRYPTION_KEY": "MDEyMzQ1Njc4OWFiY2RlZjAxMjM0NTY3ODlhYmNkZWY=",
        "LLM_MODEL": "claude-3-5-sonnet-latest",
        "ANTHROPIC_API_KEY": "sk-ant-test",
    }
    local_stt = create_stt_adapter(
        Settings(_env_file=None, STT_PROVIDER="faster_whisper", **base)  # type: ignore[arg-type]
    )
    assert isinstance(local_stt, FasterWhisperSTTAdapter)

    oa_stt = create_stt_adapter(
        Settings(
            _env_file=None,
            STT_PROVIDER="openai_whisper",
            OPENAI_API_KEY="sk-openai-test",
            **base,  # type: ignore[arg-type]
        )
    )
    assert isinstance(oa_stt, OpenAIWhisperSTTAdapter)
