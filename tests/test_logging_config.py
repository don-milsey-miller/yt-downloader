import logging
from pathlib import Path
from unittest.mock import Mock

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


def test_sanitize_message_strips_ansi_escape_sequences() -> None:
    message = "\x1b[0;32m[download]\x1b[0m Destination: demo.mp4"
    assert sanitize_message(message) == "[download] Destination: demo.mp4"


def test_yt_dlp_adapter_filters_percentage_progress_but_keeps_useful_events() -> None:
    adapter = YtDlpLogAdapter()
    adapter.logger = Mock()

    adapter.debug("\x1b[0;94m[download]\x1b[0m 74.2% of 12.00MiB")
    adapter.debug("[download] Destination: demo.mp4")
    adapter.debug("[Merger] Merging formats into demo.mp4")

    assert adapter.logger.debug.call_count == 2
    messages = [call.args[1] for call in adapter.logger.debug.call_args_list]
    assert messages == [
        "[download] Destination: demo.mp4",
        "[Merger] Merging formats into demo.mp4",
    ]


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
