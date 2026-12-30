"""Persistent job metadata and completion checks."""

from __future__ import annotations

import json
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from .config import Settings, default_queue_path
from .media import media_duration
from .naming import directory_name, snake_case


@dataclass(frozen=True, slots=True)
class JobPaths:
    directory: Path
    video: Path
    audio: Path
    transcript: Path
    metadata: Path

    @classmethod
    def create(cls, output_root: Path, title: str, url: str) -> JobPaths:
        stem = snake_case(title)
        directory = output_root / directory_name(title, url)
        return cls(
            directory=directory,
            video=directory / f"{stem}_video.mp4",
            audio=directory / f"{stem}_audio.mp3",
            transcript=directory / f"{stem}_transcript.txt",
            metadata=directory / f"{stem}_metadata.json",
        )


class JobState:
    def __init__(self, path: Path, initial: dict[str, Any]) -> None:
        self.path = path
        self.data = initial
        if path.is_file():
            try:
                existing = json.loads(path.read_text(encoding="utf-8"))
                if existing.get("source", {}).get("url") == initial["source"]["url"]:
                    self.data = existing
                    self.data["source"].update(initial["source"])
                    self.data["files"] = initial["files"]
                    self.data["mode"] = initial["mode"]
            except (OSError, json.JSONDecodeError, TypeError):
                pass

    def stage_complete(self, stage: str) -> bool:
        return bool(self.data.get("stages", {}).get(stage, {}).get("complete"))

    def mark_complete(self, stage: str, **details: Any) -> None:
        stages = self.data.setdefault("stages", {})
        stages[stage] = {
            "complete": True,
            "completed_at": datetime.now(UTC).isoformat(),
            **details,
        }
        self.save()

    def mark_incomplete(self, stage: str) -> None:
        self.data.setdefault("stages", {})[stage] = {"complete": False}
        self.save()

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.path.with_suffix(".temporary.json")
        temporary.write_text(
            json.dumps(self.data, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        temporary.replace(self.path)


class QueueCheckpoint:
    """Durable boundary checkpoint for a sequential list of download jobs."""

    def __init__(self, path: Path | None = None) -> None:
        self.path = path or default_queue_path()

    def load(self) -> dict[str, Any] | None:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError):
            return None
        if not isinstance(data, dict):
            return None
        urls = data.get("urls")
        next_index = data.get("next_index")
        if (
            not isinstance(urls, list)
            or not urls
            or not all(isinstance(url, str) for url in urls)
            or not isinstance(next_index, int)
            or next_index < 0
            or next_index > len(urls)
        ):
            return None
        return data

    def start(self, urls: list[str], *, settings: Settings | None = None) -> None:
        data: dict[str, Any] = {
            "schema_version": 2,
            "status": "running",
            "urls": list(urls),
            "next_index": 0,
            "updated_at": datetime.now(UTC).isoformat(),
        }
        if settings is not None:
            data["audio_only"] = settings.audio_only
            data["include_transcript"] = settings.include_transcript
        self._save(data)

    def resume_settings(self, settings: Settings) -> Settings:
        """Resume the saved format even if New download has since been edited."""
        data = self.load() or {}
        if not all(isinstance(data.get(key), bool) for key in ("audio_only", "include_transcript")):
            # Older checkpoints used the last saved desktop preferences.
            return settings
        return replace(
            settings,
            audio_only=data["audio_only"],
            include_transcript=data["include_transcript"],
        )

    def request_pause(self) -> None:
        self._update_status("pause_requested")

    def mark_paused(self) -> None:
        self._update_status("paused")

    def mark_running(self) -> None:
        self._update_status("running")

    def advance(self) -> bool:
        data = self.load()
        if data is None:
            return False
        data["next_index"] += 1
        data["updated_at"] = datetime.now(UTC).isoformat()
        if data["next_index"] >= len(data["urls"]):
            self.clear()
            return False
        self._save(data)
        return True

    def pending_urls(self) -> list[str]:
        data = self.load()
        if data is None:
            return []
        return list(data["urls"][data["next_index"] :])

    def clear(self) -> None:
        try:
            self.path.unlink()
        except FileNotFoundError:
            pass

    def _update_status(self, status: str) -> None:
        data = self.load()
        if data is None:
            return
        data["status"] = status
        data["updated_at"] = datetime.now(UTC).isoformat()
        self._save(data)

    def _save(self, data: dict[str, Any]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.path.with_suffix(".temporary.json")
        temporary.write_text(
            json.dumps(data, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        temporary.replace(self.path)


def initial_state(
    url: str,
    info: dict[str, Any],
    paths: JobPaths,
    mode: str = "full",
) -> dict[str, Any]:
    return {
        "schema_version": 1,
        "mode": mode,
        "source": {
            "url": url,
            "video_id": info.get("id"),
            "title": info.get("title"),
            "uploader": info.get("uploader"),
            "duration_seconds": info.get("duration"),
            "upload_date": info.get("upload_date"),
        },
        "files": {
            "video": paths.video.name,
            "audio": paths.audio.name,
            "transcript": paths.transcript.name,
            "metadata": paths.metadata.name,
        },
        "stages": {},
    }


def valid_video(path: Path) -> bool:
    return path.suffix.casefold() == ".mp4" and media_duration(path) is not None


def valid_audio(
    path: Path,
    video_path: Path | None = None,
    expected_duration: float | None = None,
) -> bool:
    audio_duration = media_duration(path)
    reference_duration = media_duration(video_path) if video_path is not None else expected_duration
    if audio_duration is None:
        return False
    if reference_duration is None:
        return True
    tolerance = max(2.0, reference_duration * 0.01)
    return abs(audio_duration - reference_duration) <= tolerance


def valid_transcript(path: Path) -> bool:
    if not path.is_file() or path.stat().st_size == 0:
        return False
    try:
        return bool(path.read_text(encoding="utf-8").strip())
    except OSError:
        return False
