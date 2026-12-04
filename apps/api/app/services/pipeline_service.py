"""Asynchronous complaint AI processing pipeline (STT -> LLM -> Embeddings -> Done)."""

from __future__ import annotations

import logging
import uuid

from app.adapters.embeddings.base import EmbeddingsAdapter, EmbeddingsError
from app.adapters.llm.base import LLMError
from app.adapters.queue.base import QueueAdapter
from app.adapters.storage.base import StorageAdapter, StorageError
from app.adapters.stt.base import STTAdapter, STTError
from app.core.config import Settings
from app.core.crypto import CryptoError, decrypt_audio_bytes
from app.models.enums import ProcessingState
from app.prompts.loader import PromptLoadError
from app.repositories.complaint_repo import ComplaintRepository
from app.services.analysis_service import AnalysisService

logger = logging.getLogger(__name__)


class PipelineService:
    """Executes background complaint processing stages and emits SSE events."""

    def __init__(
        self,
        *,
        complaint_repo: ComplaintRepository,
        storage: StorageAdapter,
        stt: STTAdapter,
        analysis_service: AnalysisService,
        embeddings: EmbeddingsAdapter | None = None,
        queue: QueueAdapter,
        settings: Settings,
    ) -> None:
        self._repo = complaint_repo
        self._storage = storage
        self._stt = stt
        self._analysis = analysis_service
        self._embeddings = embeddings
        self._queue = queue
        self._settings = settings

    def process_complaint(self, complaint_id_raw: str) -> ProcessingState:
        """Run full STT, LLM analysis, embedding generation, and persistence."""
        try:
            complaint_id = uuid.UUID(complaint_id_raw)
        except ValueError:
            logger.warning("Ignoring pipeline job with invalid complaint UUID.")
            return ProcessingState.FAILED

        complaint = self._repo.get_by_id(complaint_id)
        if complaint is None:
            logger.warning("Complaint %s not found for pipeline job.", complaint_id)
            return ProcessingState.FAILED

        try:
            # Stage 1: Transcribing
            self._repo.update_processing_state(complaint, ProcessingState.TRANSCRIBING)
            self._queue.publish_state_event(str(complaint.id), ProcessingState.TRANSCRIBING)

            encrypted_blob = self._storage.read(complaint.audio_path)
            raw_audio = decrypt_audio_bytes(encrypted_blob, self._settings.AUDIO_ENCRYPTION_KEY)
            stt_result = self._stt.transcribe(raw_audio, filename=complaint.original_filename)

            self._repo.save_transcription(
                complaint,
                transcript=stt_result.transcript,
                transcript_en=stt_result.transcript_en,
                segments=[seg.to_dict() for seg in stt_result.segments],
                language=stt_result.language,
                stt_model=stt_result.model_name,
                next_state=ProcessingState.ANALYZING,
            )
            self._queue.publish_state_event(str(complaint.id), ProcessingState.ANALYZING)

            # Stage 2: LLM Analysis + Normalization + SLA + Local 384d Summary Embedding
            analyzed = self._analysis.analyze(
                transcript_en=stt_result.transcript_en,
                detected_language=stt_result.language,
                created_at=complaint.created_at,
            )
            embedding = (
                self._embeddings.embed_text(analyzed.analysis.summary)
                if self._embeddings is not None
                else None
            )

            self._repo.save_analysis(
                complaint,
                product=analyzed.product,
                category=analyzed.analysis.category,
                summary=analyzed.analysis.summary,
                priority=analyzed.analysis.priority,
                priority_reason=analyzed.analysis.priority_reason,
                sentiment=analyzed.analysis.sentiment,
                confidence=analyzed.analysis.confidence,
                needs_review=analyzed.needs_review,
                ai_original=analyzed.ai_original,
                suggested_reply=analyzed.analysis.suggested_reply,
                key_issues=analyzed.analysis.key_issues,
                prompt_version=analyzed.prompt_version,
                llm_model=analyzed.llm_model,
                sla_due_at=analyzed.sla_due_at,
                embedding=embedding,
                next_state=ProcessingState.DONE,
            )
            self._queue.publish_state_event(str(complaint.id), ProcessingState.DONE)
            return ProcessingState.DONE

        except (
            STTError,
            LLMError,
            PromptLoadError,
            EmbeddingsError,
            StorageError,
            CryptoError,
        ) as exc:
            safe_message = str(exc)
            logger.warning(
                "Complaint %s failed during pipeline processing: %s",
                complaint.id,
                safe_message,
            )
            self._repo.update_processing_state(
                complaint,
                ProcessingState.FAILED,
                error_message=safe_message,
            )
            self._queue.publish_state_event(
                str(complaint.id),
                ProcessingState.FAILED,
                error_message=safe_message,
            )
            return ProcessingState.FAILED
        except Exception:
            safe_message = "Unexpected error while processing complaint recording."
            logger.exception("Unexpected pipeline failure for complaint %s", complaint.id)
            self._repo.update_processing_state(
                complaint,
                ProcessingState.FAILED,
                error_message=safe_message,
            )
            self._queue.publish_state_event(
                str(complaint.id),
                ProcessingState.FAILED,
                error_message=safe_message,
            )
            return ProcessingState.FAILED
