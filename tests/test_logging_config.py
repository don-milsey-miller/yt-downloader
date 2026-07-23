import logging
from pathlib import Path

from youtube_downloader.logging_config import (
    YtDlpLogAdapter,
    configure_logging,
    sanitize_message,
    sanitize_url,
)


def test_sanitize_url_removes_tracking_parameters() -> None:
    assert (
        sanitize_url("https://www.youtube.com/watch?v=abc123&si=secret&utm_source=test")
        == "https://www.youtube.com/watch?v=abc123"
    )
    assert sanitize_url("https://youtu.be/abc123?si=secret") == "https://youtu.be/abc123"


def test_sanitize_message_redacts_embedded_url() -> None:
    message = "Failed https://youtu.be/abc123?si=secret"
    assert sanitize_message(message) == "Failed https://youtu.be/abc123"


def test_rotating_file_log_captures_application_and_yt_dlp_events(tmp_path: Path) -> None:
    path = configure_logging(tmp_path)
    logging.getLogger("youtube_downloader.test").info("event=test value=ok")
    YtDlpLogAdapter().warning("Problem at https://youtu.be/abc123?si=secret")
    for handler in logging.getLogger("youtube_downloader").handlers:
        handler.flush()

    content = path.read_text(encoding="utf-8")
    assert "event=application_start" in content
    assert "event=test value=ok" in content
    assert "event=yt_dlp_warning" in content
    assert "si=secret" not in content
