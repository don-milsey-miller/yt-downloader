"""Local English transcription with faster-whisper."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from threading import Event

from .errors import AppError, ProcessingCancelled

TranscriptionProgress = Callable[[str, float | None], None]


class Transcriber:
    def __init__(self, model_name: str, device: str, compute_type: str) -> None:
        self.model_name = model_name
        self.device = device
        self.compute_type = compute_type
        self._model = None

    def _load_model(self):
        if self._model is not None:
            return self._model
        try:
            from faster_whisper import WhisperModel
        except ImportError as exc:
            raise AppError(
                "faster-whisper is not installed. Run: python -m pip install -e ."
            ) from exc
        try:
            self._model = WhisperModel(
                self.model_name,
                device=self.device,
                compute_type=self.compute_type,
            )
        except Exception as exc:
            raise AppError(
                f"Could not load transcription model '{self.model_name}': {exc}"
            ) from exc
        return self._model

    def transcribe(
        self,
        audio_path: Path,
        transcript_path: Path,
        cancel_event: Event | None = None,
        progress: TranscriptionProgress | None = None,
    ) -> Path:
        if progress:
            progress(f"Loading {self.model_name} model", None)
        model = self._load_model()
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
            for segment in segments:
                if cancel_event and cancel_event.is_set():
                    raise ProcessingCancelled("Processing cancelled.")
                text = segment.text.strip()
                if text:
                    text_segments.append(text)
                if progress:
                    ratio = min(float(segment.end) / duration, 1.0) if duration else None
                    progress("Transcribing audio", ratio)
        except ProcessingCancelled:
            raise
        except Exception as exc:
            raise AppError(f"Transcription failed: {exc}") from exc

        paragraphs = _paragraphs(text_segments)
        if not paragraphs:
            raise AppError("Transcription completed but no English speech was detected.")
        temporary = transcript_path.with_suffix(".temporary.txt")
        temporary.write_text("\n\n".join(paragraphs) + "\n", encoding="utf-8")
        temporary.replace(transcript_path)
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
