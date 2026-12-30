"""End-to-end orchestration shared by every user interface."""

from __future__ import annotations

import logging
import tempfile
import time
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from pathlib import Path
from threading import Event
from typing import Any

from .config import Settings
from .downloader import Downloader
from .errors import AppError, ProcessingCancelled
from .logging_config import sanitize_url
from .media import create_mp3, media_duration, require_media_tools
from .state import (
    JobPaths,
    JobState,
    initial_state,
    valid_audio,
    valid_transcript,
    valid_video,
)
from .transcriber import Transcriber
from .urls import validate_youtube_url

ProgressCallback = Callable[[str, str, float | None], None]
logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class JobResult:
    url: str
    directory: Path
    video: Path | None
    audio: Path
    transcript: Path | None
    skipped_stages: tuple[str, ...]


class Pipeline:
    def __init__(
        self,
        settings: Settings,
        progress: ProgressCallback | None = None,
        cancel_event: Event | None = None,
    ) -> None:
        self.settings = settings.normalized()
        self.progress = progress
        self.cancel_event = cancel_event or Event()
        self._prepared = False
        self.downloader = Downloader(
            max_height=self.settings.max_height,
            request_delay_seconds=self.settings.request_delay_seconds,
            min_download_delay_seconds=self.settings.min_download_delay_seconds,
            max_download_delay_seconds=self.settings.max_download_delay_seconds,
            concurrent_fragments=self.settings.concurrent_fragments,
            user_agent=self.settings.user_agent,
        )
        self.transcriber = Transcriber(
            model_name=self.settings.model_name,
            device=self.settings.device,
            compute_type=self.settings.compute_type,
        )

    def _emit(self, url: str, message: str, ratio: float | None = None) -> None:
        if self.progress:
            self.progress(url, message, ratio)

    def _check_cancelled(self) -> None:
        if self.cancel_event.is_set():
            raise ProcessingCancelled("Processing cancelled.")

    def preflight(self) -> None:
        """Check shared prerequisites once, before accepting jobs for this batch."""
        if not self._prepared:
            require_media_tools()
            self.downloader.validate_dependencies()
            self._prepare_output_root()
            self._prepared = True

    def process(self, url: str) -> JobResult:
        url = validate_youtube_url(url)
        safe_url = sanitize_url(url)
        job_started = time.perf_counter()
        logger.info("event=job_start url=%s", safe_url)
        self.preflight()
        self._check_cancelled()

        self._emit(url, "Reading video metadata", None)
        info = self.downloader.fetch_metadata(url)
        title = str(info.get("title") or info.get("id") or "video")
        paths = JobPaths.create(self.settings.output_dir, title, url)
        paths.directory.mkdir(parents=True, exist_ok=True)
        mode = "audio_only" if self.settings.audio_only else "full"
        state = JobState(paths.metadata, initial_state(url, info, paths, mode=mode))
        state.save()
        skipped: list[str] = []

        if self.settings.audio_only:
            return self._process_audio_only(url, safe_url, info, paths, state, job_started)

        self._check_cancelled()
        if valid_video(paths.video):
            skipped.append("video")
            if not state.stage_complete("video"):
                state.mark_complete("video", duration_seconds=media_duration(paths.video))
            self._emit(url, "Skipping completed video", 1.0)
            logger.info("event=stage_skip stage=video video_id=%s", info.get("id", "unknown"))
        else:
            stage_started = time.perf_counter()
            logger.info("event=stage_start stage=video video_id=%s", info.get("id", "unknown"))
            state.mark_incomplete("video")
            self.downloader.download(
                url,
                paths.video,
                progress=lambda message, ratio: self._emit(url, message, ratio),
                cancel_event=self.cancel_event,
                info=info,
            )
            state.mark_complete("video", duration_seconds=media_duration(paths.video))
            self._emit(url, "Video complete", 1.0)
            logger.info(
                "event=stage_complete stage=video video_id=%s elapsed_seconds=%.3f",
                info.get("id", "unknown"),
                time.perf_counter() - stage_started,
            )

        self._check_cancelled()
        if valid_audio(paths.audio, paths.video):
            skipped.append("audio")
            if not state.stage_complete("audio"):
                state.mark_complete("audio", duration_seconds=media_duration(paths.audio))
            self._emit(url, "Skipping completed audio", 1.0)
            logger.info("event=stage_skip stage=audio video_id=%s", info.get("id", "unknown"))
        else:
            stage_started = time.perf_counter()
            logger.info("event=stage_start stage=audio video_id=%s", info.get("id", "unknown"))
            state.mark_incomplete("audio")
            self._emit(url, "Extracting MP3 audio", None)
            create_mp3(paths.video, paths.audio, self.settings.mp3_quality)
            state.mark_complete("audio", duration_seconds=media_duration(paths.audio))
            self._emit(url, "Audio complete", 1.0)
            logger.info(
                "event=stage_complete stage=audio video_id=%s elapsed_seconds=%.3f",
                info.get("id", "unknown"),
                time.perf_counter() - stage_started,
            )

        self._check_cancelled()
        transcription_matches = (
            state.data.get("stages", {}).get("transcript", {}).get("model")
            == self.settings.model_name
        )
        if valid_transcript(paths.transcript) and transcription_matches:
            skipped.append("transcript")
            self._emit(url, "Skipping completed transcript", 1.0)
            logger.info(
                "event=stage_skip stage=transcript video_id=%s model=%s",
                info.get("id", "unknown"),
                self.settings.model_name,
            )
        else:
            stage_started = time.perf_counter()
            logger.info(
                "event=stage_start stage=transcript video_id=%s model=%s",
                info.get("id", "unknown"),
                self.settings.model_name,
            )
            state.mark_incomplete("transcript")
            self.transcriber.transcribe(
                paths.audio,
                paths.transcript,
                cancel_event=self.cancel_event,
                progress=lambda message, ratio: self._emit(url, message, ratio),
            )
            state.mark_complete(
                "transcript",
                model=self.settings.model_name,
                language="en",
            )
            self._emit(url, "Transcript complete", 1.0)
            logger.info(
                "event=stage_complete stage=transcript video_id=%s model=%s elapsed_seconds=%.3f",
                info.get("id", "unknown"),
                self.settings.model_name,
                time.perf_counter() - stage_started,
            )

        result = JobResult(
            url=url,
            directory=paths.directory,
            video=paths.video,
            audio=paths.audio,
            transcript=paths.transcript,
            skipped_stages=tuple(skipped),
        )
        logger.info(
            "event=job_complete url=%s video_id=%s elapsed_seconds=%.3f skipped=%s",
            safe_url,
            info.get("id", "unknown"),
            time.perf_counter() - job_started,
            ",".join(skipped) or "none",
        )
        return result

    def _process_audio_only(
        self,
        url: str,
        safe_url: str,
        info: dict[str, Any],
        paths: JobPaths,
        state: JobState,
        job_started: float,
    ) -> JobResult:
        self._check_cancelled()
        expected_duration = info.get("duration")
        if valid_audio(paths.audio, expected_duration=expected_duration):
            skipped = ("audio",)
            if not state.stage_complete("audio"):
                state.mark_complete("audio", duration_seconds=media_duration(paths.audio))
            self._emit(url, "Skipping completed audio", 1.0)
            logger.info("event=stage_skip stage=audio video_id=%s", info.get("id", "unknown"))
        else:
            skipped = ()
            stage_started = time.perf_counter()
            logger.info("event=stage_start stage=audio video_id=%s", info.get("id", "unknown"))
            state.mark_incomplete("audio")
            self.downloader.download_audio(
                url,
                paths.audio,
                quality=self.settings.mp3_quality,
                progress=lambda message, ratio: self._emit(url, message, ratio),
                cancel_event=self.cancel_event,
                info=info,
            )
            state.mark_complete("audio", duration_seconds=media_duration(paths.audio))
            self._emit(url, "Audio complete", 1.0)
            logger.info(
                "event=stage_complete stage=audio video_id=%s elapsed_seconds=%.3f",
                info.get("id", "unknown"),
                time.perf_counter() - stage_started,
            )

        result = JobResult(
            url=url,
            directory=paths.directory,
            video=None,
            audio=paths.audio,
            transcript=None,
            skipped_stages=skipped,
        )
        logger.info(
            "event=job_complete url=%s video_id=%s mode=audio_only elapsed_seconds=%.3f skipped=%s",
            safe_url,
            info.get("id", "unknown"),
            time.perf_counter() - job_started,
            ",".join(skipped) or "none",
        )
        return result

    def _prepare_output_root(self) -> None:
        try:
            self.settings.output_dir.mkdir(parents=True, exist_ok=True)
            with tempfile.TemporaryFile(dir=self.settings.output_dir):
                pass
        except OSError as exc:
            logger.exception("event=output_directory_unwritable path=%s", self.settings.output_dir)
            raise AppError(
                f"The output directory is not writable: '{self.settings.output_dir}'. "
                "Choose a folder under your user profile; administrator rights are not required."
            ) from exc

    def process_many(self, urls: Iterable[str]) -> list[JobResult]:
        return [self.process(url) for url in urls]


def public_metadata(info: dict[str, Any]) -> dict[str, Any]:
    """Reserved helper for future metadata schema migrations."""
    keys = ("id", "title", "uploader", "duration", "upload_date")
    return {key: info.get(key) for key in keys}
