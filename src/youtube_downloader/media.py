"""FFmpeg and FFprobe operations."""

from __future__ import annotations

import json
import logging
import os
import shutil
import subprocess
from pathlib import Path

from .errors import AppError, DependencyError

logger = logging.getLogger(__name__)


def _startup_info() -> subprocess.STARTUPINFO | None:
    if os.name != "nt":
        return None
    startup_info = subprocess.STARTUPINFO()
    startup_info.dwFlags |= subprocess.STARTF_USESHOWWINDOW
    return startup_info


def require_media_tools() -> None:
    missing = [name for name in ("ffmpeg", "ffprobe") if shutil.which(name) is None]
    if missing:
        raise DependencyError(
            f"Missing required executable(s): {', '.join(missing)}. "
            "Install FFmpeg and ensure its bin directory is on PATH."
        )


def run_media_command(arguments: list[str], description: str) -> None:
    logger.info("event=ffmpeg_start operation=%s", description)
    completed = subprocess.run(
        arguments,
        check=False,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        startupinfo=_startup_info(),
    )
    if completed.returncode:
        detail = completed.stderr.strip().splitlines()
        tail = "\n".join(detail[-12:])
        logger.error(
            "event=ffmpeg_failed operation=%s return_code=%s stderr=%s",
            description,
            completed.returncode,
            tail,
        )
        raise AppError(f"{description} failed.\n{tail}")
    logger.info("event=ffmpeg_complete operation=%s", description)


def media_duration(path: Path) -> float | None:
    if not path.is_file() or path.stat().st_size == 0:
        return None
    completed = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "json",
            str(path),
        ],
        check=False,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        startupinfo=_startup_info(),
    )
    if completed.returncode:
        return None
    try:
        return float(json.loads(completed.stdout)["format"]["duration"])
    except (KeyError, TypeError, ValueError, json.JSONDecodeError):
        return None


def ensure_mp4(source: Path, destination: Path) -> Path:
    """Remux media to MP4, transcoding only when stream copying is unsupported."""
    if source.resolve() == destination.resolve() and media_duration(destination):
        return destination

    destination.parent.mkdir(parents=True, exist_ok=True)
    remux_arguments = [
        "ffmpeg",
        "-y",
        "-i",
        str(source),
        "-map",
        "0:v:0",
        "-map",
        "0:a?",
        "-c",
        "copy",
        "-movflags",
        "+faststart",
        str(destination),
    ]
    remux = subprocess.run(
        remux_arguments,
        check=False,
        capture_output=True,
        startupinfo=_startup_info(),
    )
    if remux.returncode:
        logger.warning("event=mp4_remux_failed action=transcode return_code=%s", remux.returncode)
        destination.unlink(missing_ok=True)
        run_media_command(
            [
                "ffmpeg",
                "-y",
                "-i",
                str(source),
                "-map",
                "0:v:0",
                "-map",
                "0:a?",
                "-c:v",
                "libx264",
                "-preset",
                "medium",
                "-crf",
                "18",
                "-c:a",
                "aac",
                "-b:a",
                "192k",
                "-movflags",
                "+faststart",
                str(destination),
            ],
            "MP4 conversion",
        )
    if not media_duration(destination):
        raise AppError(f"FFmpeg did not create a valid MP4 file: {destination}")
    if source.resolve() != destination.resolve():
        source.unlink(missing_ok=True)
    logger.info("event=mp4_validated duration_seconds=%s", media_duration(destination))
    return destination


def create_mp3(video_path: Path, audio_path: Path, quality: int) -> Path:
    temporary_path = audio_path.with_name(f"{audio_path.stem}_temporary.mp3")
    temporary_path.unlink(missing_ok=True)
    run_media_command(
        [
            "ffmpeg",
            "-y",
            "-i",
            str(video_path),
            "-vn",
            "-c:a",
            "libmp3lame",
            "-q:a",
            str(quality),
            str(temporary_path),
        ],
        "MP3 extraction",
    )
    if not media_duration(temporary_path):
        temporary_path.unlink(missing_ok=True)
        raise AppError(f"FFmpeg did not create a valid MP3 file: {audio_path}")
    temporary_path.replace(audio_path)
    logger.info("event=mp3_validated duration_seconds=%s", media_duration(audio_path))
    return audio_path
