"""Asynchronous complaint AI processing pipeline (Phase 3: STT up to transcript)."""

from __future__ import annotations

import logging
import uuid

from app.adapters.queue.base import QueueAdapter
from app.adapters.storage.base import StorageAdapter, StorageError
from app.adapters.stt.base import STTAdapter, STTError
from app.core.config import Settings
from app.core.crypto import CryptoError, decrypt_audio_bytes
from app.models.enums import ProcessingState
from app.repositories.complaint_repo import ComplaintRepository

logger = logging.getLogger(__name__)


class PipelineService:
    """Executes background complaint processing stages and emits SSE events."""

    def __init__(
        self,
        *,
        complaint_repo: ComplaintRepository,
        storage: StorageAdapter,
        stt: STTAdapter,
        queue: QueueAdapter,
        settings: Settings,
    ) -> None:
        self._repo = complaint_repo
        self._storage = storage
        self._stt = stt
        self._queue = queue
        self._settings = settings

    def process_complaint(self, complaint_id_raw: str) -> ProcessingState:
        """Run the pipeline for `complaint_id_raw` up to transcript persistence."""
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

            # Persist transcript and advance to analyzing (LLM analysis added in Phase 4)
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
            return ProcessingState.ANALYZING

        except (STTError, StorageError, CryptoError) as exc:
            safe_message = str(exc)
            logger.warning(
                "Complaint %s failed during transcription: %s",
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
            safe_message = "Unexpected error while processing audio recording."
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
