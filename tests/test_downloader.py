import subprocess
from pathlib import Path

import pytest

from youtube_downloader.downloader import Downloader, detect_javascript_runtime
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

        def extract_info(self, _url, download):
            assert not download
            return {"id": "abc", "title": "Demo"}

    monkeypatch.setattr(
        Downloader,
        "_youtube_dl",
        staticmethod(lambda options: FakeYoutubeDL(options)),
    )
    Downloader(js_runtimes={"node": {}}).fetch_metadata("https://youtu.be/abc")

    assert captured["js_runtimes"] == {"node": {}}


def test_missing_javascript_runtime_has_actionable_message(monkeypatch) -> None:
    monkeypatch.setattr("youtube_downloader.downloader.shutil.which", lambda _name: None)

    with pytest.raises(DependencyError, match="Node.js.*PATH.*Administrator rights"):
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
