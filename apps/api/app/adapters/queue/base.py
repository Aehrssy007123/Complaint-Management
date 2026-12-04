"""Abstract queue and event-publishing adapter interface."""

from __future__ import annotations

from abc import ABC, abstractmethod

from app.models.enums import ProcessingState


class QueueError(RuntimeError):
    """Raised when enqueueing a job or publishing a pipeline event fails."""


class QueueAdapter(ABC):
    """Abstract background job queue and pub/sub event bus."""

    @abstractmethod
    def enqueue_complaint_pipeline(self, complaint_id: str) -> str:
        """Enqueue asynchronous complaint processing and return the job ID."""

    @abstractmethod
    def publish_state_event(
        self,
        complaint_id: str,
        state: ProcessingState,
        error_message: str | None = None,
    ) -> None:
        """Publish a pipeline state transition event for SSE subscribers."""
