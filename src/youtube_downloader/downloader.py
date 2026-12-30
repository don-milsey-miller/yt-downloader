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


def _video_urls_from_info(info: dict[str, Any]) -> list[str]:
    """Return unique, playable video URLs from a flat yt-dlp channel result."""
    urls: list[str] = []
    seen: set[str] = set()
    unavailable = {"needs_auth", "private", "premium_only", "subscriber_only"}

    def visit(entry: Any) -> None:
        if not isinstance(entry, dict):
            return
        children = entry.get("entries")
        if children is not None:
            for child in children:
                visit(child)
            return
        title = str(entry.get("title") or "").casefold()
        if entry.get("availability") in unavailable or title in {
            "[deleted video]",
            "[private video]",
        }:
            return
        video_id = entry.get("id")
        url = entry.get("webpage_url") or entry.get("url")
        if isinstance(url, str) and url.startswith(("http://", "https://")):
            video_url = url
        elif isinstance(video_id, str) and video_id:
            video_url = f"https://www.youtube.com/watch?v={video_id}"
        else:
            return
        if video_url not in seen:
            seen.add(video_url)
            urls.append(video_url)

    visit(info)
    return urls


def _download_failure(message: str, exc: Exception) -> AppError:
    detail = sanitize_message(str(exc))
    normalized = detail.casefold()
    rate_limit_markers = (
        "http error 429",
        "too many requests",
        "confirm you’re not a bot",
        "confirm you're not a bot",
        "sign in to confirm",
    )
    if any(marker in normalized for marker in rate_limit_markers):
        logger.warning("event=rate_limit_or_bot_challenge_detected detail=%s", detail)
        return AppError(
            "YouTube rate limiting or a bot challenge was detected. Stop the queue and "
            "wait before retrying. If it continues, increase the saved request/download "
            "delays and optionally use the current User-Agent from your own browser. "
            f"Original error: {detail}"
        )
    forbidden_markers = ("http error 403", "403 forbidden")
    if any(marker in normalized for marker in forbidden_markers):
        logger.warning("event=media_url_forbidden detail=%s", detail)
        return AppError(
            "YouTube refused the media URL (HTTP 403) after metadata was read successfully. "
            "This normally means the installed yt-dlp release is older than YouTube's current "
            "extraction requirements. Update it inside the virtual environment with "
            "'python -m pip install --upgrade \"yt-dlp[default]\"', then retry. "
            f"Original error: {detail}"
        )
    return AppError(f"{message}: {detail}")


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
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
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
        request_delay_seconds: float = 0.75,
        min_download_delay_seconds: float = 10.0,
        max_download_delay_seconds: float = 20.0,
        concurrent_fragments: int = 1,
        user_agent: str = "",
    ) -> None:
        self.max_height = max_height
        self.js_runtimes = js_runtimes
        self.request_delay_seconds = request_delay_seconds
        self.min_download_delay_seconds = min_download_delay_seconds
        self.max_download_delay_seconds = max_download_delay_seconds
        self.concurrent_fragments = concurrent_fragments
        self.user_agent = user_agent.strip()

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

    @staticmethod
    def _re_extract_error() -> type[Exception]:
        """Return the yt-dlp signal meaning 'this metadata is stale, extract again'."""
        try:
            from yt_dlp.utils import ReExtractInfo
        except ImportError:  # pragma: no cover - older or partial yt-dlp installs
            return ()  # type: ignore[return-value]
        return ReExtractInfo

    @staticmethod
    def _extract_unprocessed(ydl: Any, url: str) -> Any:
        """Extract a video without letting yt-dlp choose formats.

        Format selection must happen exactly once, in the download that uses it. A selection
        made here leaves a stale top-level media URL on the result, and reusing that for a
        download whose selector disagrees makes YouTube answer HTTP 403. Everything this app
        reads from metadata (id, title, uploader, duration, upload_date) is already present.

        A watch URL that also names a playlist resolves to a reference rather than the video,
        so follow it; the hop is bounded because only the referenced video is wanted.
        """
        info = ydl.extract_info(url, download=False, process=False)
        for _ in range(3):
            if not isinstance(info, dict) or info.get("_type") not in {"url", "url_transparent"}:
                break
            target = info.get("url")
            if not isinstance(target, str) or not target:
                break
            info = ydl.extract_info(target, download=False, process=False)
        return info

    def _extract_for_download(self, ydl: Any, url: str, info: dict[str, Any] | None) -> Any:
        """Download from an earlier extraction so one job queries YouTube once, not twice.

        A shallow copy keeps yt-dlp from mutating the caller's metadata. yt-dlp signals stale
        metadata with ReExtractInfo, and a fresh lookup is its documented answer, so that one
        case falls back rather than failing the job.
        """
        if info is None:
            return ydl.extract_info(url, download=True)
        try:
            return ydl.process_ie_result(dict(info), download=True)
        except self._re_extract_error() as exc:
            logger.info("event=metadata_reextract_required detail=%s", sanitize_message(str(exc)))
            return ydl.extract_info(url, download=True)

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
            **self._rate_control_options(include_download_delay=False),
        }
        try:
            with self._youtube_dl(options) as ydl:
                info = self._extract_unprocessed(ydl, url)
        except Exception as exc:
            raise _download_failure("Could not read YouTube metadata", exc) from None
        if not info or info.get("_type") in {"playlist", "multi_video"}:
            raise AppError("The URL did not resolve to one YouTube video.")
        logger.info("event=metadata_complete video_id=%s", info.get("id", "unknown"))
        return info

    def list_profile_videos(self, url: str) -> list[str]:
        """Enumerate the publicly available uploads exposed by a YouTube profile."""
        self.validate_dependencies()
        logger.info("event=profile_lookup_start url=%s", sanitize_url(url))
        options = {
            "color": "no_color",
            "js_runtimes": self.js_runtimes,
            "quiet": True,
            "no_warnings": False,
            "skip_download": True,
            "extract_flat": "in_playlist",
            "ignoreerrors": True,
            "lazy_playlist": False,
            "logger": YtDlpLogAdapter(),
            **self._rate_control_options(include_download_delay=False),
        }
        try:
            with self._youtube_dl(options) as ydl:
                info = ydl.extract_info(url, download=False)
        except Exception as exc:
            raise _download_failure("Could not read YouTube profile", exc) from None
        if not isinstance(info, dict):
            raise AppError("The URL did not resolve to a YouTube profile.")
        urls = _video_urls_from_info(info)
        if not urls:
            raise AppError("No available videos were found for this YouTube profile.")
        logger.info("event=profile_lookup_complete video_count=%d", len(urls))
        return urls

    def download(
        self,
        url: str,
        destination: Path,
        progress: ProgressCallback | None = None,
        cancel_event: Event | None = None,
        info: dict[str, Any] | None = None,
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
            "concurrent_fragment_downloads": self.concurrent_fragments,
            "progress_hooks": [progress_hook],
            "logger": YtDlpLogAdapter(),
            **self._rate_control_options(include_download_delay=True),
        }
        try:
            with self._youtube_dl(options) as ydl:
                result = self._extract_for_download(ydl, url, info)
                prepared = Path(ydl.prepare_filename(result))
        except ProcessingCancelled:
            raise
        except Exception as exc:
            raise _download_failure("Video download failed", exc) from None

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
        info: dict[str, Any] | None = None,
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
            "concurrent_fragment_downloads": self.concurrent_fragments,
            "progress_hooks": [progress_hook],
            "postprocessors": [
                {
                    "key": "FFmpegExtractAudio",
                    "preferredcodec": "mp3",
                    "preferredquality": str(quality),
                }
            ],
            "logger": YtDlpLogAdapter(),
            **self._rate_control_options(include_download_delay=True),
        }
        try:
            with self._youtube_dl(options) as ydl:
                self._extract_for_download(ydl, url, info)
        except ProcessingCancelled:
            raise
        except Exception as exc:
            raise _download_failure("Audio download failed", exc) from None

        if not destination.is_file():
            raise AppError("yt-dlp completed without producing an MP3 audio file.")
        return destination

    def _rate_control_options(self, include_download_delay: bool) -> dict[str, Any]:
        options: dict[str, Any] = {
            "sleep_interval_requests": self.request_delay_seconds,
        }
        if include_download_delay:
            options["sleep_interval"] = self.min_download_delay_seconds
            options["max_sleep_interval"] = self.max_download_delay_seconds
        if self.user_agent:
            options["http_headers"] = {"User-Agent": self.user_agent}
        return options
