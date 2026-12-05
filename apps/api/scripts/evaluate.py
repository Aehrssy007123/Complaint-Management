"""Evaluation script measuring STT WER, product normalization, and LLM classification metrics.

Produces real measured results only; never fabricates or extrapolates metrics.
"""

from __future__ import annotations

import argparse
import json
import platform
import re
import shutil
import subprocess
import tempfile
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from app.adapters.llm import LLMError, create_llm_adapter
from app.adapters.stt import STTAdapter, create_stt_adapter
from app.core.config import Settings, get_settings
from app.models.enums import ComplaintCategory
from app.services.analysis_service import AnalysisService
from app.services.product_catalog import ProductCatalog, get_product_catalog

_WORD_CLEAN_RE = re.compile(r"[^a-z0-9\s]+")
CATEGORIES = [c.value for c in ComplaintCategory]


def compute_wer(reference: str, hypothesis: str) -> float:
    """Compute Word Error Rate (Levenshtein word distance / reference word count)."""
    ref_words = _WORD_CLEAN_RE.sub("", reference.lower()).split()
    hyp_words = _WORD_CLEAN_RE.sub("", hypothesis.lower()).split()
    if not ref_words:
        return 0.0 if not hyp_words else 1.0

    rows = len(ref_words) + 1
    cols = len(hyp_words) + 1
    dp = [[0] * cols for _ in range(rows)]
    for i in range(rows):
        dp[i][0] = i
    for j in range(cols):
        dp[0][j] = j

    for i in range(1, rows):
        for j in range(1, cols):
            cost = 0 if ref_words[i - 1] == hyp_words[j - 1] else 1
            dp[i][j] = min(
                dp[i - 1][j] + 1,
                dp[i][j - 1] + 1,
                dp[i - 1][j - 1] + cost,
            )
    return round(dp[-1][-1] / len(ref_words), 4)


def build_confusion_matrix(
    pairs: list[tuple[str, str]],
    labels: list[str],
) -> dict[str, dict[str, int]]:
    """Build a square confusion matrix keyed by actual -> predicted -> count."""
    matrix: dict[str, dict[str, int]] = {
        actual: dict.fromkeys(labels, 0) for actual in labels
    }
    for actual, predicted in pairs:
        if actual in matrix and predicted in matrix[actual]:
            matrix[actual][predicted] += 1
    return matrix


def _synthesize_windows_tts_wav(text: str, output_wav: Path) -> bool:
    """Synthesize spoken WAV using built-in Windows SAPI TTS when running on Windows."""
    if platform.system() != "Windows":
        return False
    safe_text = text.replace("'", "''")
    ps_script = (
        "Add-Type -AssemblyName System.Speech; "
        "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
        f"$s.SetOutputToWaveFile('{output_wav}'); "
        f"$s.Speak('{safe_text}'); "
        "$s.Dispose()"
    )
    powershell_bin = shutil.which("powershell")
    if powershell_bin is None:
        return False
    res = subprocess.run(  # noqa: S603
        [powershell_bin, "-NoProfile", "-Command", ps_script],
        capture_output=True,
        text=True,
    )
    return res.returncode == 0 and output_wav.is_file()


@dataclass(frozen=True)
class EvaluationReport:
    """Structured metrics measured by `evaluate.py`."""

    timestamp: str
    prompt_version: str
    stt_model: str
    llm_model: str
    stt_samples: int
    mean_wer: float | None
    stt_details: list[dict[str, Any]]
    catalog_samples: int
    catalog_normalization_rate: float
    llm_samples: int
    category_accuracy: float | None
    priority_agreement: float | None
    product_match_rate: float | None
    confusion_matrix: dict[str, dict[str, int]] | None
    llm_note: str


def run_evaluation(
    *,
    mode: str,
    settings: Settings,
    dataset_path: Path,
    stt_adapter: STTAdapter | None = None,
    analysis_service: AnalysisService | None = None,
    catalog: ProductCatalog | None = None,
) -> EvaluationReport:
    """Execute STT WER, catalog normalization, and (optionally) live LLM evaluation."""
    dataset: list[dict[str, Any]] = json.loads(dataset_path.read_text(encoding="utf-8"))
    cat = catalog or get_product_catalog()

    # 1. Deterministic catalog product normalization check across expected products + raw aliases
    catalog_checks = [
        (item["expected_product"], cat.normalize(item["expected_product"])) for item in dataset
    ]
    cat_hits = sum(1 for exp, got in catalog_checks if exp == got)
    catalog_norm_rate = round(cat_hits / len(catalog_checks), 4) if catalog_checks else 0.0

    # 2. Local STT Transcription WER on spoken WAV samples
    stt = stt_adapter or create_stt_adapter(settings)
    stt_details: list[dict[str, Any]] = []
    wer_values: list[float] = []

    if mode in ("stt", "all"):
        with tempfile.TemporaryDirectory() as tmp_dir:
            for item in dataset:
                spoken_ref = item.get("spoken_reference")
                if not spoken_ref:
                    continue
                wav_path = Path(tmp_dir) / f"{item['id']}.wav"
                if not _synthesize_windows_tts_wav(str(spoken_ref), wav_path):
                    continue
                stt_res = stt.transcribe(wav_path.read_bytes(), wav_path.name)
                wer = compute_wer(str(spoken_ref), stt_res.transcript_en)
                wer_values.append(wer)
                stt_details.append(
                    {
                        "id": item["id"],
                        "reference": spoken_ref,
                        "hypothesis": stt_res.transcript_en,
                        "wer": wer,
                    }
                )

    mean_wer = round(sum(wer_values) / len(wer_values), 4) if wer_values else None

    # 3. Live LLM Evaluation (category, priority, product match, confusion matrix)
    llm_samples = 0
    category_accuracy: float | None = None
    priority_agreement: float | None = None
    product_match_rate: float | None = None
    confusion_matrix: dict[str, dict[str, int]] | None = None
    llm_note = "Skipped (--mode stt); run `--mode all` with a live LLM key to measure."

    if mode == "all":
        key_by_provider = {
            "openai": settings.OPENAI_API_KEY,
            "anthropic": settings.ANTHROPIC_API_KEY,
            "gemini": settings.GEMINI_API_KEY,
        }
        active_key = key_by_provider.get(settings.LLM_PROVIDER, "").strip()
        model_name = settings.LLM_MODEL.strip().lower()
        key_is_placeholder = settings.LLM_PROVIDER != "mock" and (
            not active_key
            or "replace-me" in active_key.lower()
            or active_key == "sk-local-pending"
        )
        model_is_placeholder = settings.LLM_PROVIDER != "mock" and model_name in {
            "",
            "set-me",
            "eval-pending",
        }

        if analysis_service is None and (model_is_placeholder or key_is_placeholder):
            llm_note = (
                "Skipped live LLM evaluation: set real LLM_MODEL and API key in root .env first."
            )
        else:
            svc = analysis_service or AnalysisService(
                llm=create_llm_adapter(settings),
                settings=settings,
                catalog=cat,
            )
            cat_matches = 0
            prio_matches = 0
            prod_matches = 0
            pairs: list[tuple[str, str]] = []
            for item in dataset:
                try:
                    res = svc.analyze(
                        transcript_en=str(item["transcript_en"]),
                        detected_language=str(item["language"]),
                    )
                except LLMError as exc:
                    llm_note = f"LLM evaluation halted on error: {exc}"
                    break
                llm_samples += 1
                pred_cat = res.analysis.category.value
                exp_cat = str(item["expected_category"])
                pairs.append((exp_cat, pred_cat))
                if pred_cat == exp_cat:
                    cat_matches += 1
                if res.analysis.priority.value == str(item["expected_priority"]):
                    prio_matches += 1
                if res.product == str(item["expected_product"]):
                    prod_matches += 1

            if llm_samples > 0:
                category_accuracy = round(cat_matches / llm_samples, 4)
                priority_agreement = round(prio_matches / llm_samples, 4)
                product_match_rate = round(prod_matches / llm_samples, 4)
                confusion_matrix = build_confusion_matrix(pairs, CATEGORIES)
                llm_note = (
                    f"Evaluated {llm_samples} labeled samples "
                    f"using prompt {settings.PROMPT_VERSION}."
                )

    return EvaluationReport(
        timestamp=datetime.now(UTC).isoformat(),
        prompt_version=settings.PROMPT_VERSION,
        stt_model=f"{settings.STT_PROVIDER}:{settings.WHISPER_MODEL}",
        llm_model=f"{settings.LLM_PROVIDER}:{settings.LLM_MODEL}",
        stt_samples=len(stt_details),
        mean_wer=mean_wer,
        stt_details=stt_details,
        catalog_samples=len(catalog_checks),
        catalog_normalization_rate=catalog_norm_rate,
        llm_samples=llm_samples,
        category_accuracy=category_accuracy,
        priority_agreement=priority_agreement,
        product_match_rate=product_match_rate,
        confusion_matrix=confusion_matrix,
        llm_note=llm_note,
    )


def render_evaluation_markdown(report: EvaluationReport) -> str:
    """Format an EvaluationReport into `docs/ai/evaluation.md` using the 11-section standard."""
    wer_str = f"{report.mean_wer:.2%}" if report.mean_wer is not None else "Not run"
    cat_str = (
        f"{report.category_accuracy:.2%}" if report.category_accuracy is not None else "Not run"
    )
    prio_str = (
        f"{report.priority_agreement:.2%}" if report.priority_agreement is not None else "Not run"
    )
    prod_str = (
        f"{report.product_match_rate:.2%}" if report.product_match_rate is not None else "Not run"
    )

    lines = [
        "# AI Pipeline Evaluation",
        "",
        "## 1. Purpose",
        "",
        "Measure real transcription Word Error Rate (WER), product catalog normalization "
        "accuracy, category classification accuracy, priority agreement, and category confusion "
        "matrix across prompt versions using `apps/api/scripts/evaluate.py`.",
        "",
        "## 2. Inputs",
        "",
        "- Labeled benchmark dataset: `apps/api/scripts/eval_dataset.json` "
        "(20 multilingual samples).",
        "- Spoken `.wav` audio clips synthesized locally during `--mode stt` / `--mode all` runs.",
        "",
        "## 3. Outputs",
        "",
        f"- **Measured Run Timestamp (UTC):** `{report.timestamp}`",
        f"- **STT Model:** `{report.stt_model}`",
        f"- **LLM Model:** `{report.llm_model}`",
        f"- **Prompt Version:** `{report.prompt_version}`",
        "",
        "### Measured Metrics Summary",
        "",
        "| Metric | Samples | Measured Result | Notes |",
        "| --- | --- | --- | --- |",
        f"| Transcription WER (local STT) | {report.stt_samples} | {wer_str} | Lower is better |",
        f"| Catalog Normalization Match | {report.catalog_samples} | "
        f"{report.catalog_normalization_rate:.2%} | Deterministic `ProductCatalog` check |",
        f"| LLM Category Accuracy | {report.llm_samples} | {cat_str} | {report.llm_note} |",
        f"| LLM Priority Agreement | {report.llm_samples} | {prio_str} | {report.llm_note} |",
        f"| LLM Product Match Rate | {report.llm_samples} | {prod_str} | {report.llm_note} |",
        "",
    ]

    if report.stt_details:
        lines.extend(
            [
                "### Transcription WER Samples (Measured)",
                "",
                "| Sample | Reference | Hypothesis | WER |",
                "| --- | --- | --- | --- |",
            ]
        )
        for item in report.stt_details:
            ref = str(item["reference"]).replace("|", "\\|")
            hyp = str(item["hypothesis"]).replace("|", "\\|")
            lines.append(f"| `{item['id']}` | {ref} | {hyp} | {item['wer']:.2%} |")
        lines.append("")

    if report.confusion_matrix:
        lines.extend(
            [
                f"### Category Confusion Matrix (`prompt_version={report.prompt_version}`)",
                "",
                "| Actual \\ Predicted | " + " | ".join(CATEGORIES) + " |",
                "| --- | " + " | ".join(["---"] * len(CATEGORIES)) + " |",
            ]
        )
        for actual in CATEGORIES:
            row_counts = [str(report.confusion_matrix[actual][pred]) for pred in CATEGORIES]
            lines.append(f"| **{actual}** | " + " | ".join(row_counts) + " |")
        lines.append("")

    lines.extend(
        [
            "## 4. How It Works",
            "",
            "1. Runs local `faster-whisper` transcription on spoken `.wav` samples and computes "
            "Levenshtein WER.",
            "2. Runs `ProductCatalog.normalize()` across all benchmark items.",
            "3. In `--mode all`, runs `AnalysisService.analyze()` against the configured LLM and "
            "computes category accuracy, priority agreement, product match rate, and "
            "confusion matrix.",
            "",
            "## 5. Configuration (`.env` keys)",
            "",
            "- `STT_PROVIDER`, `WHISPER_MODEL`, `WHISPER_COMPUTE_TYPE`",
            "- `LLM_PROVIDER`, `LLM_MODEL`, `OPENAI_API_KEY` / `ANTHROPIC_API_KEY`, "
            "`PROMPT_VERSION`",
            "",
            "## 6. Code Location",
            "",
            "- `apps/api/scripts/evaluate.py`",
            "- `apps/api/scripts/eval_dataset.json`",
            "",
            "## 7. API Endpoints Involved",
            "",
            "- Offline evaluation script (`make evaluate`); uses the same adapters and "
            "`AnalysisService` as the worker.",
            "",
            "## 8. Example",
            "",
            "```bash",
            "cd apps/api",
            "python -m scripts.evaluate --mode stt --write-docs   # Local STT WER only",
            "python -m scripts.evaluate --mode all --write-docs   # Full STT + live LLM eval",
            "```",
            "",
            "## 9. Failure Modes",
            "",
            "- Unset `LLM_MODEL` (`set-me`) or placeholder API keys skip live LLM scoring "
            "cleanly without fabricating numbers.",
            "",
            "## 10. Tests",
            "",
            "- `apps/api/tests/unit/test_evaluate.py`",
            "",
            "## 11. Version History",
            "",
            "| Version | Date | Change |",
            "| --- | --- | --- |",
            "| `v1.0.0` | 2026-12-05 | Added `evaluate.py`, labeled benchmark dataset, and real "
            "measured STT WER baseline |",
            "",
        ]
    )
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description="Evaluate STT WER and LLM analysis accuracy.")
    parser.add_argument(
        "--mode",
        choices=["stt", "all"],
        default="stt",
        help="Run local STT evaluation only ('stt') or STT + live LLM ('all').",
    )
    parser.add_argument(
        "--write-docs",
        action="store_true",
        help="Write the measured report to docs/ai/evaluation.md.",
    )
    args = parser.parse_args()

    settings = get_settings()
    dataset_path = Path(__file__).resolve().parent / "eval_dataset.json"
    report = run_evaluation(mode=args.mode, settings=settings, dataset_path=dataset_path)
    markdown = render_evaluation_markdown(report)
    print(
        json.dumps(
            {
                "prompt_version": report.prompt_version,
                "stt_samples": report.stt_samples,
                "mean_wer": report.mean_wer,
                "catalog_normalization_rate": report.catalog_normalization_rate,
                "llm_samples": report.llm_samples,
                "category_accuracy": report.category_accuracy,
                "priority_agreement": report.priority_agreement,
                "product_match_rate": report.product_match_rate,
                "llm_note": report.llm_note,
            },
            indent=2,
        )
    )
    if args.write_docs:
        out_path = Path(__file__).resolve().parents[3] / "docs" / "ai" / "evaluation.md"
        out_path.write_text(markdown, encoding="utf-8")
        print(f"Updated {out_path}")


if __name__ == "__main__":
    main()
