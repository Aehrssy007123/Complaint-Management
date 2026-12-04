# Speech-to-Text (STT)

## 1. Purpose

Convert uploaded customer/dealer voice recordings into timestamped transcript segments, detect the spoken language (`English`, `Hindi`, `Marathi`, or `Hinglish`), and produce an English translation when the source language is non-English — all locally by default so raw audio never leaves the server.

## 2. Inputs

- Decrypted raw audio bytes (`.wav`, `.mp3`, `.m4a`, `.ogg`, `.webm`, `.flac`)
- Original filename (used only for container suffix hint when writing an ephemeral temp file)

## 3. Outputs

- `transcript`: Full spoken transcript (stored encrypted via `EncryptedText`)
- `transcript_en`: English text (identical to `transcript` when `language == "English"`, or translated locally via Whisper `task="translate"` otherwise; stored encrypted)
- `transcript_segments`: List of `{start, end, text}` timestamped objects in seconds (stored in `JSONB`)
- `language`: Normalized label (`English` | `Hindi` | `Marathi` | `Hinglish`)
- `stt_model`: Recorded provider and model identifier (e.g. `faster-whisper:small`)

## 4. How It Works

1. `FasterWhisperSTTAdapter` (default) writes decrypted audio bytes to a temporary file inside the worker, executes `WhisperModel.transcribe(..., vad_filter=True, beam_size=5)`, and deletes the temp file in a `finally` block.
2. Silero VAD (`vad_filter=True`) filters non-speech silence/noise before decoding.
3. Detected ISO language code (`en`, `hi`, `mr`) plus script mixing (Devanagari + Latin tokens for `Hinglish`) is normalized by `normalize_detected_language()`.
4. If the language is non-English, `WhisperModel.transcribe(..., task="translate", vad_filter=True)` generates `transcript_en` locally without sending audio externally.
5. Swapping `STT_PROVIDER=openai_whisper` routes to `OpenAIWhisperSTTAdapter` via `/v1/audio/transcriptions` and `/v1/audio/translations` (used only when explicitly configured).

## 5. Configuration (`.env` keys)

| Key | Default | Description |
| --- | --- | --- |
| `STT_PROVIDER` | `faster_whisper` | Adapter selector (`faster_whisper` \| `openai_whisper`) |
| `WHISPER_MODEL` | `small` | Model size or name passed to STT adapter |
| `WHISPER_COMPUTE_TYPE` | `int8` | CTranslate2 compute precision (`int8`, `float16`, `float32`) |
| `OPENAI_API_KEY` | `""` | Required only when `STT_PROVIDER=openai_whisper` |

## 6. Code Location

- Interface & language normalization: `apps/api/app/adapters/stt/base.py`
- Local adapter: `apps/api/app/adapters/stt/faster_whisper.py`
- OpenAI adapter: `apps/api/app/adapters/stt/openai_whisper.py`
- Factory: `apps/api/app/adapters/stt/__init__.py`

## 7. API Endpoints Involved

- Triggered asynchronously after `POST /api/v1/complaints` and `POST /api/v1/complaints/{id}/retry`.

## 8. Example

```json
{
  "language": "Hindi",
  "stt_model": "faster-whisper:small",
  "transcript": "मेरा GBRU यूनिट चालू नहीं हो रहा है।",
  "transcript_en": "My GBRU unit is not turning on.",
  "transcript_segments": [
    { "start": 0.0, "end": 2.8, "text": "मेरा GBRU यूनिट चालू नहीं हो रहा है।" }
  ]
}
```

## 9. Failure Modes

- **Silent / noise-only audio:** Empty VAD segments raise `SilentOrUnintelligibleAudioError`.
- **Unsupported language:** Whisper language code outside `{en, hi, mr}` raises `UnsupportedLanguageError`.
- **Timeout / provider failure:** Raises `STTTimeoutError` or `STTError` with a safe non-PII message.

## 10. Tests

- `apps/api/tests/unit/test_stt.py` (VAD option, local translation pass, Hinglish detection, silent audio, unsupported language, OpenAI timeout, factory switching)

## 11. Version History

| Version | Date | Change |
| --- | --- | --- |
| `v0.1.0` | 2026-12-04 | Added `STTAdapter`, `FasterWhisperSTTAdapter`, `OpenAIWhisperSTTAdapter`, and language normalization |
