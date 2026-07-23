"""Persistent, privacy-conscious application logging."""

from __future__ import annotations

import logging
import os
import platform
import re
from logging.handlers import RotatingFileHandler
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlsplit, urlunsplit

from . import __version__

LOGGER_NAME = "youtube_downloader"
LOG_FILENAME = "yt_downloader.log"
URL_PATTERN = re.compile(r"https?://[^\s<>\"']+", re.IGNORECASE)
ANSI_ESCAPE_PATTERN = re.compile(
    r"\x1b(?:\[[0-?]*[ -/]*[@-~]|\][^\x07]*(?:\x07|\x1b\\))"
)
DOWNLOAD_PROGRESS_PATTERN = re.compile(r"^\[download\]\s+\d+(?:\.\d+)?%")
_configured_path: Path | None = None


def default_log_dir() -> Path:
    local_app_data = os.environ.get("LOCALAPPDATA")
    root = Path(local_app_data) if local_app_data else Path.home() / "AppData" / "Local"
    return root / "yt_downloader" / "logs"


def configure_logging(log_dir: Path | None = None) -> Path:
    """Configure one UTF-8 rotating file handler and return the active log path."""
    global _configured_path
    logger = logging.getLogger(LOGGER_NAME)
    if _configured_path is not None:
        return _configured_path

    target_dir = (log_dir or default_log_dir()).expanduser().resolve()
    target_dir.mkdir(parents=True, exist_ok=True)
    log_path = target_dir / LOG_FILENAME
    handler = RotatingFileHandler(
        log_path,
        maxBytes=5 * 1024 * 1024,
        backupCount=5,
        encoding="utf-8",
    )
    handler.setLevel(logging.DEBUG)
    handler.setFormatter(
        logging.Formatter(
            "%(asctime)s %(levelname)s %(name)s %(message)s",
            datefmt="%Y-%m-%dT%H:%M:%S%z",
        )
    )
    logger.setLevel(logging.DEBUG)
    logger.propagate = False
    logger.addHandler(handler)
    _configured_path = log_path
    logger.info(
        "event=application_start version=%s process_id=%s python=%s platform=%s log_path=%s",
        __version__,
        os.getpid(),
        platform.python_version(),
        platform.platform(),
        log_path,
    )
    return log_path


def active_log_path() -> Path:
    return _configured_path or default_log_dir() / LOG_FILENAME


def flush_logs() -> None:
    for handler in logging.getLogger(LOGGER_NAME).handlers:
        handler.flush()


def sanitize_url(url: str) -> str:
    """Keep the video identifier while removing tracking and authentication parameters."""
    try:
        parts = urlsplit(url)
        query = parse_qs(parts.query)
        safe_query = urlencode({"v": query["v"][0]}) if query.get("v") else ""
        return urlunsplit((parts.scheme, parts.netloc, parts.path, safe_query, ""))
    except (TypeError, ValueError):
        return "<invalid-url>"


def sanitize_message(message: str) -> str:
    without_ansi = ANSI_ESCAPE_PATTERN.sub("", str(message))
    return URL_PATTERN.sub(lambda match: sanitize_url(match.group(0)), without_ansi)


class YtDlpLogAdapter:
    """Route yt-dlp diagnostics into the application log with URL redaction."""

    def __init__(self) -> None:
        self.logger = logging.getLogger(f"{LOGGER_NAME}.yt_dlp")

    def debug(self, message: str) -> None:
        # yt-dlp prefixes some informational messages with [debug].
        sanitized = sanitize_message(message)
        if DOWNLOAD_PROGRESS_PATTERN.match(sanitized.strip()):
            return
        self.logger.debug("event=yt_dlp message=%s", sanitized)

    def warning(self, message: str) -> None:
        self.logger.warning("event=yt_dlp_warning message=%s", sanitize_message(message))

    def error(self, message: str) -> None:
        self.logger.error("event=yt_dlp_error message=%s", sanitize_message(message))
