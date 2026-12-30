import subprocess
from pathlib import Path

import pytest

from youtube_downloader.downloader import (
    Downloader,
    _download_failure,
    _video_urls_from_info,
    detect_javascript_runtime,
)
from youtube_downloader.errors import DependencyError


def test_metadata_explicitly_enables_selected_javascript_runtime(monkeypatch) -> None:
    captured: dict[str, object] = {}

    class FakeYoutubeDL:
        def __init__(self, options):
            captured.update(options)

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def extract_info(self, _url, download, process=True):
            assert not download
            assert not process, "metadata must not apply yt-dlp's own format selection"
            return {"id": "abc", "title": "Demo"}

    monkeypatch.setattr(
        Downloader,
        "_youtube_dl",
        staticmethod(lambda options: FakeYoutubeDL(options)),
    )
    Downloader(js_runtimes={"node": {}}).fetch_metadata("https://youtu.be/abc")

    assert captured["js_runtimes"] == {"node": {}}


def test_profile_lookup_uses_flat_extraction_and_returns_available_videos(monkeypatch) -> None:
    captured: dict[str, object] = {}

    class FakeYoutubeDL:
        def __init__(self, options):
            captured.update(options)

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def extract_info(self, _url, download):
            assert not download
            return {
                "_type": "playlist",
                "entries": [
                    {"id": "first", "title": "First"},
                    {
                        "id": "second",
                        "title": "Second",
                        "webpage_url": "https://www.youtube.com/watch?v=second",
                    },
                    {"id": "private", "title": "[Private video]"},
                    None,
                ],
            }

    monkeypatch.setattr(
        Downloader,
        "_youtube_dl",
        staticmethod(lambda options: FakeYoutubeDL(options)),
    )
    urls = Downloader(js_runtimes={"node": {}}).list_profile_videos(
        "https://www.youtube.com/@creator"
    )

    assert urls == [
        "https://www.youtube.com/watch?v=first",
        "https://www.youtube.com/watch?v=second",
    ]
    assert captured["extract_flat"] == "in_playlist"
    assert captured["skip_download"] is True
    assert captured["ignoreerrors"] is True


def test_video_url_extraction_flattens_nested_lists_and_deduplicates() -> None:
    info = {
        "entries": [
            {"entries": [{"id": "one"}, {"id": "one"}]},
            {"id": "two", "url": "https://youtu.be/two"},
            {"id": "locked", "availability": "private"},
        ]
    }

    assert _video_urls_from_info(info) == [
        "https://www.youtube.com/watch?v=one",
        "https://youtu.be/two",
    ]


def test_missing_javascript_runtime_has_actionable_message(monkeypatch) -> None:
    monkeypatch.setattr("youtube_downloader.downloader.shutil.which", lambda _name: None)

    with pytest.raises(DependencyError, match="Node.js.*Setup.exe"):
        detect_javascript_runtime()


def test_unresponsive_javascript_runtime_has_actionable_message(monkeypatch) -> None:
    monkeypatch.setattr("youtube_downloader.downloader.shutil.which", lambda _name: "node")

    def timeout(*_args, **_kwargs):
        raise subprocess.TimeoutExpired("node --version", 5)

    monkeypatch.setattr("youtube_downloader.downloader.subprocess.run", timeout)

    with pytest.raises(DependencyError, match="could not be started"):
        detect_javascript_runtime()


def test_download_uses_1080p_first_and_regenerates_invalid_output(
    monkeypatch, tmp_path: Path
) -> None:
    captured: dict[str, object] = {}

    class FakeYoutubeDL:
        def __init__(self, options):
            captured.update(options)
            self.options = options

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def extract_info(self, _url, download):
            assert download
            output = Path(self.options["outtmpl"].replace("%(ext)s", "mp4"))
            output.write_bytes(b"valid-enough-for-mocked-downloader")
            return {"id": "abc", "title": "Demo", "ext": "mp4"}

        def prepare_filename(self, _result):
            return self.options["outtmpl"].replace("%(ext)s", "mp4")

    monkeypatch.setattr(
        Downloader,
        "_youtube_dl",
        staticmethod(lambda options: FakeYoutubeDL(options)),
    )
    destination = tmp_path / "demo_video.mp4"
    result = Downloader(max_height=1080, js_runtimes={"node": {}}).download(
        "https://youtu.be/abc", destination
    )

    assert result == destination
    assert "height<=1080" in str(captured["format"])
    assert captured["merge_output_format"] == "mp4"
    assert captured["overwrites"] is True
    assert captured["color"] == "no_color"
    assert captured["js_runtimes"] == {"node": {}}


def test_audio_download_uses_audio_stream_and_mp3_postprocessor(
    monkeypatch, tmp_path: Path
) -> None:
    captured: dict[str, object] = {}

    class FakeYoutubeDL:
        def __init__(self, options):
            captured.update(options)
            self.options = options

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def extract_info(self, _url, download):
            assert download
            Path(self.options["outtmpl"].replace("%(ext)s", "mp3")).write_bytes(b"mp3")
            return {"id": "abc", "title": "Demo", "ext": "webm"}

    monkeypatch.setattr(
        Downloader,
        "_youtube_dl",
        staticmethod(lambda options: FakeYoutubeDL(options)),
    )
    destination = tmp_path / "demo_audio.mp3"
    result = Downloader(js_runtimes={"node": {}}).download_audio(
        "https://youtu.be/abc", destination, quality=2
    )

    assert result == destination
    assert captured["format"] == "bestaudio/best"
    assert captured["color"] == "no_color"
    assert captured["js_runtimes"] == {"node": {}}
    assert captured["postprocessors"] == [
        {
            "key": "FFmpegExtractAudio",
            "preferredcodec": "mp3",
            "preferredquality": "2",
        }
    ]


def test_rate_control_options_use_conservative_defaults_and_custom_user_agent() -> None:
    downloader = Downloader(js_runtimes={"node": {}}, user_agent="Mozilla/5.0 test")

    metadata_options = downloader._rate_control_options(include_download_delay=False)
    download_options = downloader._rate_control_options(include_download_delay=True)

    assert metadata_options == {
        "sleep_interval_requests": 0.75,
        "http_headers": {"User-Agent": "Mozilla/5.0 test"},
    }
    assert download_options == {
        "sleep_interval_requests": 0.75,
        "sleep_interval": 10.0,
        "max_sleep_interval": 20.0,
        "http_headers": {"User-Agent": "Mozilla/5.0 test"},
    }


def test_rate_limit_error_has_actionable_guidance() -> None:
    error = _download_failure("Video download failed", RuntimeError("HTTP Error 429"))

    assert "rate limiting" in str(error)
    assert "increase the saved" in str(error)
    assert "User-Agent" in str(error)


def test_forbidden_media_url_suggests_the_windows_update() -> None:
    error = _download_failure(
        "Video download failed",
        RuntimeError("ERROR: unable to download video data: HTTP Error 403: Forbidden"),
    )

    assert "HTTP 403" in str(error)
    assert "Setup.exe" in str(error)
    assert "pip install" not in str(error)


def test_forbidden_media_url_is_recognised_from_ffmpeg_wording() -> None:
    error = _download_failure(
        "Video download failed",
        RuntimeError("Server returned 403 Forbidden (access denied)"),
    )

    assert "Setup.exe" in str(error)


def test_rate_limit_guidance_wins_over_the_forbidden_branch() -> None:
    error = _download_failure(
        "Video download failed",
        RuntimeError("HTTP Error 429: Too Many Requests"),
    )

    assert "rate limiting" in str(error)
    assert "Setup.exe" not in str(error)


class _RecordingYoutubeDL:
    """Records how a download obtained its info dict."""

    def __init__(self, options, calls):
        self.options = options
        self.calls = calls

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def _write_output(self):
        Path(self.options["outtmpl"].replace("%(ext)s", "mp4")).write_bytes(b"downloaded")

    def extract_info(self, _url, download, process=True):
        self.calls.append("extract_info")
        if download:
            self._write_output()
        return {"id": "abc", "title": "Demo", "ext": "mp4"}

    def process_ie_result(self, info, download):
        self.calls.append("process_ie_result")
        assert download
        assert "url" not in info, "reused metadata must carry no format selection residue"
        self._write_output()
        return {**info, "ext": "mp4"}

    def prepare_filename(self, _result):
        return self.options["outtmpl"].replace("%(ext)s", "mp4")


def test_download_reuses_metadata_instead_of_querying_youtube_twice(
    monkeypatch, tmp_path: Path
) -> None:
    calls: list[str] = []
    monkeypatch.setattr(
        Downloader,
        "_youtube_dl",
        staticmethod(lambda options: _RecordingYoutubeDL(options, calls)),
    )

    Downloader(js_runtimes={"node": {}}).download(
        "https://youtu.be/abc",
        tmp_path / "demo.mp4",
        info={"id": "abc", "title": "Demo", "formats": [{"format_id": "140"}]},
    )

    assert calls == ["process_ie_result"]


def test_download_without_metadata_still_extracts(monkeypatch, tmp_path: Path) -> None:
    calls: list[str] = []
    monkeypatch.setattr(
        Downloader,
        "_youtube_dl",
        staticmethod(lambda options: _RecordingYoutubeDL(options, calls)),
    )

    Downloader(js_runtimes={"node": {}}).download("https://youtu.be/abc", tmp_path / "demo.mp4")

    assert calls == ["extract_info"]


def test_download_re_extracts_when_yt_dlp_reports_stale_metadata(
    monkeypatch, tmp_path: Path
) -> None:
    from yt_dlp.utils import ReExtractInfo

    calls: list[str] = []

    class StaleYoutubeDL(_RecordingYoutubeDL):
        def process_ie_result(self, info, download):
            self.calls.append("process_ie_result")
            raise ReExtractInfo("player has expired", expected=True)

    monkeypatch.setattr(
        Downloader,
        "_youtube_dl",
        staticmethod(lambda options: StaleYoutubeDL(options, calls)),
    )

    Downloader(js_runtimes={"node": {}}).download(
        "https://youtu.be/abc", tmp_path / "demo.mp4", info={"id": "abc"}
    )

    assert calls == ["process_ie_result", "extract_info"]


def test_metadata_follows_a_watch_url_that_also_names_a_playlist(monkeypatch) -> None:
    seen: list[str] = []

    class RedirectingYoutubeDL:
        def __init__(self, options):
            self.options = options

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def extract_info(self, url, download, process=True):
            assert not process
            seen.append(url)
            if "list=" in url:
                return {"_type": "url", "url": "https://www.youtube.com/watch?v=abc"}
            return {"id": "abc", "title": "Demo", "duration": 19}

    monkeypatch.setattr(
        Downloader,
        "_youtube_dl",
        staticmethod(lambda options: RedirectingYoutubeDL(options)),
    )

    info = Downloader(js_runtimes={"node": {}}).fetch_metadata(
        "https://www.youtube.com/watch?v=abc&list=PL123"
    )

    assert info["title"] == "Demo"
    assert seen == [
        "https://www.youtube.com/watch?v=abc&list=PL123",
        "https://www.youtube.com/watch?v=abc",
    ]
