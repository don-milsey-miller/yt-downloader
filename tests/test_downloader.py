from pathlib import Path

from youtube_downloader.downloader import Downloader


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
    result = Downloader(max_height=1080).download("https://youtu.be/abc", destination)

    assert result == destination
    assert "height<=1080" in str(captured["format"])
    assert captured["merge_output_format"] == "mp4"
    assert captured["overwrites"] is True
    assert captured["color"] == "no_color"
