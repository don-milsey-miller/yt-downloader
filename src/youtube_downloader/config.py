"""Runtime settings."""

from __future__ import annotations

import json
import math
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


def default_output_dir() -> Path:
    """Return a stable per-user media directory that does not require elevation."""
    return Path.home() / "Videos" / "yt_downloader"


def default_config_dir() -> Path:
    """Return the per-user directory for preferences and queue checkpoints."""
    local_app_data = os.environ.get("LOCALAPPDATA")
    root = Path(local_app_data) if local_app_data else Path.home() / ".config"
    return root / "yt_downloader"


def default_settings_path() -> Path:
    return default_config_dir() / "settings.json"


def default_queue_path() -> Path:
    return default_config_dir() / "queue.json"


@dataclass(frozen=True, slots=True)
class Settings:
    """Settings shared by the CLI, GUI, and processing pipeline."""

    output_dir: Path = field(default_factory=default_output_dir)
    model_name: str = "small.en"
    max_height: int = 1080
    mp3_quality: int = 2
    device: str = "cpu"
    compute_type: str = "int8"
    audio_only: bool = True
    include_transcript: bool = False
    request_delay_seconds: float = 0.75
    min_download_delay_seconds: float = 10.0
    max_download_delay_seconds: float = 20.0
    concurrent_fragments: int = 1
    user_agent: str = ""

    def normalized(self) -> Settings:
        request_delay = float(self.request_delay_seconds)
        minimum_delay = float(self.min_download_delay_seconds)
        maximum_delay = float(self.max_download_delay_seconds)
        concurrent_fragments = int(self.concurrent_fragments)
        if (
            not all(math.isfinite(value) for value in (request_delay, minimum_delay, maximum_delay))
            or request_delay < 0
            or minimum_delay < 0
            or maximum_delay < minimum_delay
        ):
            raise ValueError(
                "Rate-control delays must be non-negative, and the maximum download "
                "delay must be at least the minimum."
            )
        if concurrent_fragments < 1 or concurrent_fragments > 8:
            raise ValueError("Concurrent fragments must be between 1 and 8.")
        user_agent = self.user_agent.strip()
        if "\r" in user_agent or "\n" in user_agent:
            raise ValueError("The User-Agent must be a single line.")
        return Settings(
            output_dir=self.output_dir.expanduser().resolve(),
            model_name=self.model_name,
            max_height=self.max_height,
            mp3_quality=self.mp3_quality,
            device=self.device,
            compute_type=self.compute_type,
            audio_only=self.audio_only,
            include_transcript=self.include_transcript,
            request_delay_seconds=request_delay,
            min_download_delay_seconds=minimum_delay,
            max_download_delay_seconds=maximum_delay,
            concurrent_fragments=concurrent_fragments,
            user_agent=user_agent,
        )


def load_settings(path: Path | None = None) -> Settings:
    """Load saved user settings, falling back safely when the file is absent or invalid."""
    settings_path = path or default_settings_path()
    try:
        data = json.loads(settings_path.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            return Settings()
        # Version 0.3 included a transcript with every saved video preference.
        audio_only = bool(data.get("audio_only", True))
        return Settings(
            output_dir=Path(data.get("output_dir", default_output_dir())),
            model_name=str(data.get("model_name", "small.en")),
            audio_only=audio_only,
            include_transcript=bool(data.get("include_transcript", not audio_only)),
            request_delay_seconds=float(data.get("request_delay_seconds", 0.75)),
            min_download_delay_seconds=float(data.get("min_download_delay_seconds", 10.0)),
            max_download_delay_seconds=float(data.get("max_download_delay_seconds", 20.0)),
            concurrent_fragments=int(data.get("concurrent_fragments", 1)),
            user_agent=str(data.get("user_agent", "")),
        ).normalized()
    except (OSError, json.JSONDecodeError, TypeError, ValueError):
        return Settings()


def save_settings(settings: Settings, path: Path | None = None) -> Path:
    """Atomically persist the user-editable settings."""
    normalized = settings.normalized()
    settings_path = path or default_settings_path()
    data: dict[str, Any] = {
        "schema_version": 2,
        "output_dir": str(normalized.output_dir),
        "model_name": normalized.model_name,
        "audio_only": normalized.audio_only,
        "include_transcript": normalized.include_transcript,
        "request_delay_seconds": normalized.request_delay_seconds,
        "min_download_delay_seconds": normalized.min_download_delay_seconds,
        "max_download_delay_seconds": normalized.max_download_delay_seconds,
        "concurrent_fragments": normalized.concurrent_fragments,
        "user_agent": normalized.user_agent,
    }
    settings_path.parent.mkdir(parents=True, exist_ok=True)
    temporary = settings_path.with_suffix(".temporary.json")
    temporary.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    temporary.replace(settings_path)
    return settings_path
