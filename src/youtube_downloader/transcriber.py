"""Local English transcription with faster-whisper."""

from __future__ import annotations

import logging
import time
from collections.abc import Callable
from pathlib import Path
from threading import Event

from .errors import AppError, ProcessingCancelled
from .speech import check_cancelled, ensure_speech, prepare_model

TranscriptionProgress = Callable[[str, float | None], None]
logger = logging.getLogger(__name__)


class Transcriber:
    def __init__(self, model_name: str, device: str, compute_type: str) -> None:
        self.model_name = model_name
        self.device = device
        self.compute_type = compute_type
        self._model = None

    def _load_model(self, cancel_event: Event | None, progress: TranscriptionProgress | None):
        check_cancelled(cancel_event)
        if self._model is not None:
            return self._model
        started = time.perf_counter()
        logger.info(
            "event=model_load_start model=%s device=%s compute_type=%s",
            self.model_name,
            self.device,
            self.compute_type,
        )
        if progress:
            progress("Preparing transcript tools", None)
        try:
            WhisperModel = ensure_speech(cancel_event, progress)
            prepare_model(self.model_name, cancel_event, progress)
            check_cancelled(cancel_event)
            if progress:
                progress("Loading the English speech model", None)
            self._model = WhisperModel(
                self.model_name,
                device=self.device,
                compute_type=self.compute_type,
                local_files_only=True,
            )
        except AppError:
            raise
        except Exception as exc:
            logger.exception("event=model_load_failed model=%s", self.model_name)
            raise AppError(
                "Could not load the English speech model. Check your free disk space and try again."
            ) from exc
        logger.info(
            "event=model_load_complete model=%s elapsed_seconds=%.3f",
            self.model_name,
            time.perf_counter() - started,
        )
        return self._model

    def transcribe(
        self,
        audio_path: Path,
        transcript_path: Path,
        cancel_event: Event | None = None,
        progress: TranscriptionProgress | None = None,
    ) -> Path:
        model = self._load_model(cancel_event, progress)
        check_cancelled(cancel_event)
        started = time.perf_counter()
        logger.info("event=transcription_start model=%s", self.model_name)
        try:
            segments, info = model.transcribe(
                str(audio_path),
                language="en",
                beam_size=5,
                vad_filter=True,
                condition_on_previous_text=True,
            )
            duration = float(getattr(info, "duration", 0) or 0)
            text_segments: list[str] = []
            last_logged_percent = -10
            for segment in segments:
                check_cancelled(cancel_event)
                text = segment.text.strip()
                if text:
                    text_segments.append(text)
                if progress:
                    ratio = min(float(segment.end) / duration, 1.0) if duration else None
                    progress("Transcribing audio", ratio)
                    if ratio is not None:
                        percent = int(ratio * 10) * 10
                        if percent >= last_logged_percent + 10:
                            logger.debug(
                                "event=transcription_progress model=%s percent=%s",
                                self.model_name,
                                min(percent, 100),
                            )
                            last_logged_percent = percent
        except ProcessingCancelled:
            raise
        except Exception as exc:
            logger.exception("event=transcription_failed model=%s", self.model_name)
            raise AppError(f"Transcription failed: {exc}") from exc

        check_cancelled(cancel_event)
        paragraphs = _paragraphs(text_segments)
        if not paragraphs:
            raise AppError("Transcription completed but no English speech was detected.")
        temporary = transcript_path.with_suffix(".temporary.txt")
        temporary.write_text("\n\n".join(paragraphs) + "\n", encoding="utf-8")
        temporary.replace(transcript_path)
        logger.info(
            "event=transcription_complete model=%s segments=%s paragraphs=%s elapsed_seconds=%.3f",
            self.model_name,
            len(text_segments),
            len(paragraphs),
            time.perf_counter() - started,
        )
        return transcript_path


def _paragraphs(segments: list[str], target_length: int = 600) -> list[str]:
    paragraphs: list[str] = []
    current: list[str] = []
    current_length = 0
    for segment in segments:
        separator_length = 1 if current else 0
        if current and current_length + separator_length + len(segment) > target_length:
            paragraphs.append(" ".join(current))
            current = []
            current_length = 0
            separator_length = 0
        current.append(segment)
        current_length += separator_length + len(segment)
    if current:
        paragraphs.append(" ".join(current))
    return paragraphs
