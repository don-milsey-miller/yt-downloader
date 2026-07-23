"""URL collection and validation."""

from __future__ import annotations

from pathlib import Path
from urllib.parse import urlparse

from .errors import InvalidUrlError

YOUTUBE_HOSTS = {
    "youtube.com",
    "www.youtube.com",
    "m.youtube.com",
    "music.youtube.com",
    "youtu.be",
    "www.youtu.be",
}

YOUTUBE_PROFILE_PREFIXES = ("@", "channel/", "c/", "user/")


def validate_youtube_url(url: str) -> str:
    candidate = url.strip()
    parsed = urlparse(candidate)
    if parsed.scheme not in {"http", "https"} or parsed.hostname not in YOUTUBE_HOSTS:
        raise InvalidUrlError(f"Not a supported YouTube URL: {candidate or '<empty>'}")
    if not parsed.path or parsed.path == "/":
        raise InvalidUrlError(f"YouTube URL does not identify a video: {candidate}")
    return candidate


def validate_youtube_profile_url(url: str) -> str:
    """Validate a YouTube channel/profile URL suitable for enumerating uploads."""
    candidate = url.strip()
    parsed = urlparse(candidate)
    path = parsed.path.strip("/")
    if (
        parsed.scheme not in {"http", "https"}
        or parsed.hostname not in YOUTUBE_HOSTS - {"youtu.be", "www.youtu.be"}
        or not path
        or not path.startswith(YOUTUBE_PROFILE_PREFIXES)
    ):
        raise InvalidUrlError(
            "Enter a YouTube profile URL such as "
            "https://www.youtube.com/@handle or https://www.youtube.com/channel/CHANNEL_ID."
        )
    return candidate


def read_url_file(path: Path) -> list[str]:
    try:
        lines = path.read_text(encoding="utf-8-sig").splitlines()
    except OSError as exc:
        raise InvalidUrlError(f"Could not read URL file '{path}': {exc}") from exc
    return [line.strip() for line in lines if line.strip() and not line.lstrip().startswith("#")]


def collect_urls(arguments: list[str], url_file: Path | None = None) -> list[str]:
    candidates = list(arguments)
    if url_file is not None:
        candidates.extend(read_url_file(url_file))

    unique: list[str] = []
    seen: set[str] = set()
    for candidate in candidates:
        validated = validate_youtube_url(candidate)
        if validated not in seen:
            seen.add(validated)
            unique.append(validated)
    return unique
