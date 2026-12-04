"""Unit tests for `scripts/evaluate.py` WER, confusion matrix, and report generation."""

from __future__ import annotations

import json
from pathlib import Path

from app.adapters.llm import LLMAdapter, LLMCompletionResult
from app.core.config import Settings
from scripts.evaluate import (
    CATEGORIES,
    build_confusion_matrix,
    compute_wer,
    render_evaluation_markdown,
    run_evaluation,
)


class _DummySTT:
    def transcribe(self, audio_bytes: bytes, filename: str) -> object:
        raise NotImplementedError


class _FixedLLM(LLMAdapter):
    def generate_json(self, **kwargs: object) -> LLMCompletionResult:
        del kwargs
        return LLMCompletionResult(
            raw_text=json.dumps(
                {
                    "product": "GBRU",
                    "category": "Manufacturing Issue",
                    "summary": "GBRU unit leak reported.",
                    "priority": "High",
                    "priority_reason": "Safety hazard.",
                    "sentiment": "Angry",
                    "confidence": 0.9,
                    "suggested_reply": "We are dispatching a technician.",
                    "key_issues": ["Gas leak"],
                }
            ),
            model_name="openai:gpt-4o-mini",
        )


def test_wer_and_confusion_matrix_math() -> None:
    """WER and confusion matrix compute exact edit distance and category counts."""
    assert compute_wer("Gas is leaking now", "Gas is leaking now") == 0.0
    assert compute_wer("Gas is leaking now", "Gas is broken now") == 0.25

    cm = build_confusion_matrix(
        [
            ("Manufacturing Issue", "Manufacturing Issue"),
            ("Manufacturing Issue", "Product Bug"),
            ("Late Delivery", "Late Delivery"),
        ],
        CATEGORIES,
    )
    assert cm["Manufacturing Issue"]["Manufacturing Issue"] == 1
    assert cm["Manufacturing Issue"]["Product Bug"] == 1
    assert cm["Late Delivery"]["Late Delivery"] == 1


def test_evaluation_runner_with_mocked_llm(tmp_path: Path) -> None:
    """run_evaluation scores categories/priorities/products cleanly without fabricating data."""
    dataset_path = tmp_path / "eval.json"
    dataset_path.write_text(
        json.dumps(
            [
                {
                    "id": "t1",
                    "language": "English",
                    "transcript_en": "Gas leak in GBRU unit.",
                    "expected_product": "GBRU",
                    "expected_category": "Manufacturing Issue",
                    "expected_priority": "High",
                }
            ]
        ),
        encoding="utf-8",
    )
    settings = Settings(
        _env_file=None,
        APP_ENV="test",
        DATABASE_URL="postgresql+psycopg://u:p@localhost:5432/db",
        REDIS_URL="redis://localhost:6379/0",
        JWT_SECRET="test-jwt-secret-at-least-32-chars-long",
        ADMIN_SEED_EMAIL="admin@shoption.in",
        ADMIN_SEED_PASSWORD="strongpassword123",
        DATA_ENCRYPTION_KEYS="MDEyMzQ1Njc4OWFiY2RlZjAxMjM0NTY3ODlhYmNkZWY=",
        AUDIO_ENCRYPTION_KEY="ZmVkY2JhOTg3NjU0MzIxMGZlZGNiYTk4NzY1NDMyMTA=",
        LLM_PROVIDER="openai",
        LLM_MODEL="gpt-4o-mini",
        OPENAI_API_KEY="sk-openai-test",
    )

    from app.services.analysis_service import AnalysisService

    report = run_evaluation(
        mode="all",
        settings=settings,
        dataset_path=dataset_path,
        stt_adapter=_DummySTT(),  # type: ignore[arg-type]
        analysis_service=AnalysisService(llm=_FixedLLM(), settings=settings),
    )
    assert report.llm_samples == 1
    assert report.category_accuracy == 1.0
    assert report.priority_agreement == 1.0
    assert report.product_match_rate == 1.0
    assert report.mean_wer is None  # No spoken_reference in this test subset
    md = render_evaluation_markdown(report)
    assert "100.00%" in md
    assert "Not run" in md
