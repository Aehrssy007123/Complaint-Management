# AI Pipeline Evaluation

## 1. Purpose

Measure real transcription Word Error Rate (WER), product catalog normalization accuracy, category classification accuracy, priority agreement, and category confusion matrix across prompt versions using `apps/api/scripts/evaluate.py`.

## 2. Inputs

- Labeled benchmark dataset: `apps/api/scripts/eval_dataset.json` (20 multilingual samples).
- Spoken `.wav` audio clips synthesized locally during `--mode stt` / `--mode all` runs.

## 3. Outputs

- **Measured Run Timestamp (UTC):** `2026-12-04T22:29:32.667730+00:00`
- **STT Model:** `faster_whisper:tiny`
- **LLM Model:** `openai:eval-pending`
- **Prompt Version:** `v1`

### Measured Metrics Summary

| Metric | Samples | Measured Result | Notes |
| --- | --- | --- | --- |
| Transcription WER (local STT) | 6 | 7.16% | Lower is better |
| Catalog Normalization Match | 20 | 100.00% | Deterministic `ProductCatalog` check |
| LLM Category Accuracy | 0 | Not run | Skipped (--mode stt); run `--mode all` with a live LLM key to measure. |
| LLM Priority Agreement | 0 | Not run | Skipped (--mode stt); run `--mode all` with a live LLM key to measure. |
| LLM Product Match Rate | 0 | Not run | Skipped (--mode stt); run `--mode all` with a live LLM key to measure. |

### Transcription WER Samples (Measured)

| Sample | Reference | Hypothesis | WER |
| --- | --- | --- | --- |
| `eval-01` | Gas is leaking from the inlet weld of my biogas unit since yesterday morning. | Gas is leaking from the inlet weld of my bio gas unit since yesterday morning. | 14.29% |
| `eval-02` | The tax number on my machine invoice is wrong and the dealer overcharged me. | The tax number on my machine invoice is wrong and the dealer overcharged me. | 0.00% |
| `eval-03` | My soil moisture sensor turns on, but the app shows zero percent all day. | My soil moisture sensor turns on, but the app shows 0% all day. | 14.29% |
| `eval-04` | I ordered a solar pump controller fifteen days ago and it still has not arrived. | I ordered a solar pump controller 15 days ago and it still has not arrived. | 6.67% |
| `eval-05` | The chaff cutter stand holes do not align with the motor plate. | The Chaff Cutter stand holes do not align with the motor plate. | 0.00% |
| `eval-06` | We unboxed the power sprayer unit today and the tank seam is cracked. | We unbox the power sprayer unit today and the tank seam is cracked. | 7.69% |

## 4. How It Works

1. Runs local `faster-whisper` transcription on spoken `.wav` samples and computes Levenshtein WER.
2. Runs `ProductCatalog.normalize()` across all benchmark items.
3. In `--mode all`, runs `AnalysisService.analyze()` against the configured LLM and computes category accuracy, priority agreement, product match rate, and confusion matrix.

## 5. Configuration (`.env` keys)

- `STT_PROVIDER`, `WHISPER_MODEL`, `WHISPER_COMPUTE_TYPE`
- `LLM_PROVIDER`, `LLM_MODEL`, `OPENAI_API_KEY` / `ANTHROPIC_API_KEY`, `PROMPT_VERSION`

## 6. Code Location

- `apps/api/scripts/evaluate.py`
- `apps/api/scripts/eval_dataset.json`

## 7. API Endpoints Involved

- Offline evaluation script (`make evaluate`); uses the same adapters and `AnalysisService` as the worker.

## 8. Example

```bash
cd apps/api
python -m scripts.evaluate --mode stt --write-docs   # Local STT WER only
python -m scripts.evaluate --mode all --write-docs   # Full STT + live LLM eval
```

## 9. Failure Modes

- Unset `LLM_MODEL` (`set-me`) or placeholder API keys skip live LLM scoring cleanly without fabricating numbers.

## 10. Tests

- `apps/api/tests/unit/test_evaluate.py`

## 11. Version History

| Version | Date | Change |
| --- | --- | --- |
| `v1.0.0` | 2026-12-05 | Added `evaluate.py`, labeled benchmark dataset, and real measured STT WER baseline |
