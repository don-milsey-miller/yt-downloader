"""Sequential queue processing for a background worker, independent of the GUI."""

from __future__ import annotations

import logging
from collections.abc import Callable
from threading import Event

from .config import Settings
from .errors import AppError, ProcessingCancelled
from .logging_config import sanitize_url
from .pipeline import Pipeline
from .state import QueueCheckpoint

logger = logging.getLogger(__name__)


class QueueRunner:
    """Run one batch or resume attempt. Only the worker writes the checkpoint."""

    def __init__(
        self,
        settings: Settings,
        checkpoint: QueueCheckpoint,
        emit: Callable[[str, object], None],
    ) -> None:
        self.settings = settings
        self.checkpoint = checkpoint
        self.emit = emit
        self._pause = Event()
        self._cancel = Event()

    def request_pause(self) -> None:
        self._pause.set()

    def cancel(self) -> None:
        self._cancel.set()

    def _progress(self, url: str, message: str, ratio: float | None) -> None:
        self.emit("progress", (url, message, ratio))

    def run(self, urls: list[str], *, resume: bool = False) -> None:
        """Block until the worker emits one terminal event, including on setup errors."""
        try:
            outcome = self._run(list(urls), resume)
        except Exception as exc:
            logger.exception("event=queue_failed")
            self.emit("error", str(exc) or "Processing failed. See the log for details.")
        else:
            self.emit(outcome, None)

    def _run(self, urls: list[str], resume: bool) -> str:
        if not urls:
            raise AppError("Enter at least one URL to start a download.")
        pipeline = Pipeline(self.settings, progress=self._progress, cancel_event=self._cancel)
        pipeline.preflight()
        if self._cancel.is_set():
            return "cancelled"

        if resume:
            if urls != self.checkpoint.pending_urls():
                raise AppError("The saved queue has changed. Reopen the app to reload it.")
            self.checkpoint.mark_running()
        else:
            self.checkpoint.start(urls, settings=self.settings)
        self.emit("ready", None)

        for url in urls:
            if self._cancel.is_set():
                break
            self.emit("job_start", url)
            try:
                result = pipeline.process(url)
            except ProcessingCancelled:
                break
            except AppError as exc:
                logger.exception("event=job_failed url=%s", sanitize_url(url))
                self.emit("job_error", (url, str(exc)))
            else:
                self.emit("job_partial" if result.transcript_error else "job_success", result)

            has_more = self.checkpoint.advance()
            if self._cancel.is_set():
                break
            if has_more and self._pause.is_set():
                self.checkpoint.mark_paused()
                return "paused"
        else:
            return "complete"

        logger.info("event=processing_cancelled")
        self.checkpoint.clear()
        return "cancelled"
