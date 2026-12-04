"""Background RQ task functions executed by the worker process."""

from __future__ import annotations

from app.adapters.embeddings import create_embeddings_adapter
from app.adapters.llm import create_llm_adapter
from app.adapters.queue import create_queue_adapter
from app.adapters.storage import create_storage_adapter
from app.adapters.stt import create_stt_adapter
from app.core.config import get_settings
from app.core.logging import configure_logging
from app.db.session import get_session_factory
from app.models.enums import ProcessingState
from app.repositories.complaint_repo import ComplaintRepository
from app.services.analysis_service import AnalysisService
from app.services.pipeline_service import PipelineService


def process_complaint_job(complaint_id: str) -> str:
    """RQ entrypoint for asynchronous audio transcription and complaint analysis."""
    settings = get_settings()
    configure_logging(settings.LOG_LEVEL)

    storage = create_storage_adapter(settings)
    stt = create_stt_adapter(settings)
    llm = create_llm_adapter(settings)
    embeddings = create_embeddings_adapter(settings)
    queue = create_queue_adapter(settings)
    analysis_service = AnalysisService(llm=llm, settings=settings)

    session_factory = get_session_factory()
    with session_factory() as db:
        repo = ComplaintRepository(db)
        pipeline = PipelineService(
            complaint_repo=repo,
            storage=storage,
            stt=stt,
            analysis_service=analysis_service,
            embeddings=embeddings,
            queue=queue,
            settings=settings,
        )
        final_state: ProcessingState = pipeline.process_complaint(complaint_id)
        return final_state.value
