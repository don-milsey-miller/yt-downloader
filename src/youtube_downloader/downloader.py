"""YouTube metadata and media download integration."""

from __future__ import annotations

import logging
import shutil
import subprocess
from collections.abc import Callable
from pathlib import Path
from threading import Event
from typing import Any

from .errors import AppError, DependencyError, ProcessingCancelled
from .logging_config import YtDlpLogAdapter, sanitize_message, sanitize_url
from .media import ensure_mp4

ProgressCallback = Callable[[str, float | None], None]
logger = logging.getLogger(__name__)


def detect_javascript_runtime() -> dict[str, dict[str, str]]:
    """Return yt-dlp configuration for the supported Node.js executable on PATH."""
    node_path = shutil.which("node")
    if node_path is None:
        raise DependencyError(
            "Node.js is required for reliable YouTube extraction. Install the current Node.js "
            "LTS release for your user account, ensure 'node' is on PATH, and restart the app. "
            "Administrator rights are not required."
        )
    try:
        completed = subprocess.run(
            [node_path, "--version"],
            check=False,
            capture_output=True,
            text=True,
            timeout=5,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise DependencyError(
            f"Node.js was found at '{node_path}' but could not be started: {exc}"
        ) from exc
    if completed.returncode:
        raise DependencyError(
            f"Node.js was found at '{node_path}' but 'node --version' failed. "
            "Repair the Node.js installation or update PATH."
        )
    version = completed.stdout.strip() or completed.stderr.strip() or "unknown"
    logger.info("event=javascript_runtime_selected runtime=node version=%s", version)
    return {"node": {}}


class Downloader:
    def __init__(
        self,
        max_height: int = 1080,
        js_runtimes: dict[str, dict[str, str]] | None = None,
    ) -> None:
        self.max_height = max_height
        self.js_runtimes = js_runtimes

    def validate_dependencies(self) -> None:
        if self.js_runtimes is None:
            self.js_runtimes = detect_javascript_runtime()

    @staticmethod
    def _youtube_dl(options: dict[str, Any]):
        try:
            import yt_dlp
        except ImportError as exc:
            raise AppError("yt-dlp is not installed. Run: python -m pip install -e .") from exc
        return yt_dlp.YoutubeDL(options)

    def fetch_metadata(self, url: str) -> dict[str, Any]:
        self.validate_dependencies()
        logger.info("event=metadata_start url=%s", sanitize_url(url))
        options = {
            "color": "no_color",
            "js_runtimes": self.js_runtimes,
            "quiet": True,
            "no_warnings": False,
            "noplaylist": True,
            "skip_download": True,
            "logger": YtDlpLogAdapter(),
        }
        try:
            with self._youtube_dl(options) as ydl:
                info = ydl.extract_info(url, download=False)
        except Exception as exc:
            detail = sanitize_message(str(exc))
            raise AppError(f"Could not read YouTube metadata: {detail}") from None
        if not info or info.get("_type") == "playlist":
            raise AppError("The URL did not resolve to one YouTube video.")
        logger.info("event=metadata_complete video_id=%s", info.get("id", "unknown"))
        return info

    def download(
        self,
        url: str,
        destination: Path,
        progress: ProgressCallback | None = None,
        cancel_event: Event | None = None,
    ) -> Path:
        self.validate_dependencies()
        destination.parent.mkdir(parents=True, exist_ok=True)
        output_template = str(destination.with_suffix(".%(ext)s"))
        selector = (
            f"bv*[height<={self.max_height}][ext=mp4]+ba[ext=m4a]/"
            f"b[height<={self.max_height}][ext=mp4]/"
            f"bv*[height<={self.max_height}]+ba/"
            f"b[height<={self.max_height}]/bv*+ba/b"
        )

        def progress_hook(data: dict[str, Any]) -> None:
            if cancel_event and cancel_event.is_set():
                raise ProcessingCancelled("Processing cancelled.")
            if progress is None:
                return
            if data.get("status") == "downloading":
                total = data.get("total_bytes") or data.get("total_bytes_estimate")
                downloaded = data.get("downloaded_bytes", 0)
                ratio = downloaded / total if total else None
                progress("Downloading video", ratio)
            elif data.get("status") == "finished":
                progress("Merging video and audio", None)

        options = {
            "color": "no_color",
            "js_runtimes": self.js_runtimes,
            "format": selector,
            "outtmpl": output_template,
            "merge_output_format": "mp4",
            "noplaylist": True,
            "quiet": True,
            "no_warnings": False,
            "continuedl": True,
            # Pipeline validation prevents replacing healthy output. If a final file is corrupt,
            # yt-dlp must be allowed to regenerate it while retaining resumable .part files.
            "overwrites": True,
            "retries": 5,
            "fragment_retries": 5,
            "concurrent_fragment_downloads": 4,
            "progress_hooks": [progress_hook],
            "logger": YtDlpLogAdapter(),
        }
        try:
            with self._youtube_dl(options) as ydl:
                result = ydl.extract_info(url, download=True)
                prepared = Path(ydl.prepare_filename(result))
        except ProcessingCancelled:
            raise
        except Exception as exc:
            detail = sanitize_message(str(exc))
            raise AppError(f"Video download failed: {detail}") from None

        if destination.is_file():
            return destination

        candidates = [
            path
            for path in destination.parent.glob(f"{destination.stem}.*")
            if path.is_file() and path.suffix.casefold() not in {".part", ".ytdl"}
        ]
        if prepared.is_file() and prepared not in candidates:
            candidates.insert(0, prepared)
        if not candidates:
            raise AppError("yt-dlp completed without producing a video file.")
        source = max(candidates, key=lambda path: path.stat().st_size)
        return ensure_mp4(source, destination)

    def download_audio(
        self,
        url: str,
        destination: Path,
        quality: int = 2,
        progress: ProgressCallback | None = None,
        cancel_event: Event | None = None,
    ) -> Path:
        """Download and convert the best audio stream without retaining a video file."""
        self.validate_dependencies()
        destination.parent.mkdir(parents=True, exist_ok=True)
        output_template = str(destination.with_suffix(".%(ext)s"))

        def progress_hook(data: dict[str, Any]) -> None:
            if cancel_event and cancel_event.is_set():
                raise ProcessingCancelled("Processing cancelled.")
            if progress is None:
                return
            if data.get("status") == "downloading":
                total = data.get("total_bytes") or data.get("total_bytes_estimate")
                downloaded = data.get("downloaded_bytes", 0)
                ratio = downloaded / total if total else None
                progress("Downloading audio", ratio)
            elif data.get("status") == "finished":
                progress("Converting audio to MP3", None)

        options = {
            "color": "no_color",
            "js_runtimes": self.js_runtimes,
            "format": "bestaudio/best",
            "outtmpl": output_template,
            "noplaylist": True,
            "quiet": True,
            "no_warnings": False,
            "continuedl": True,
            "overwrites": True,
            "retries": 5,
            "fragment_retries": 5,
            "concurrent_fragment_downloads": 4,
            "progress_hooks": [progress_hook],
            "postprocessors": [
                {
                    "key": "FFmpegExtractAudio",
                    "preferredcodec": "mp3",
                    "preferredquality": str(quality),
                }
            ],
            "logger": YtDlpLogAdapter(),
        }
        try:
            with self._youtube_dl(options) as ydl:
                ydl.extract_info(url, download=True)
        except ProcessingCancelled:
            raise
        except Exception as exc:
            detail = sanitize_message(str(exc))
            raise AppError(f"Audio download failed: {detail}") from None

        if not destination.is_file():
            raise AppError("yt-dlp completed without producing an MP3 audio file.")
        return destination
