from pathlib import Path

import pytest

from youtube_downloader.config import Settings
from youtube_downloader.errors import AppError
from youtube_downloader.pipeline import Pipeline


def test_prepare_output_root_creates_writable_user_selection(tmp_path: Path) -> None:
    output = tmp_path / "new_output"
    Pipeline(Settings(output_dir=output))._prepare_output_root()
    assert output.is_dir()


def test_prepare_output_root_reports_unwritable_selection(tmp_path: Path) -> None:
    output = tmp_path / "not_a_directory"
    output.write_text("occupied", encoding="utf-8")
    with pytest.raises(AppError, match="not writable"):
        Pipeline(Settings(output_dir=output))._prepare_output_root()


def test_audio_only_pipeline_skips_video_and_transcription(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.setattr("youtube_downloader.pipeline.require_media_tools", lambda: None)
    monkeypatch.setattr("youtube_downloader.pipeline.media_duration", lambda _path: 60.0)
    monkeypatch.setattr(
        "youtube_downloader.pipeline.valid_audio",
        lambda _path, **_kwargs: False,
    )
    pipeline = Pipeline(Settings(output_dir=tmp_path, audio_only=True))
    monkeypatch.setattr(
        pipeline.downloader,
        "fetch_metadata",
        lambda _url: {"id": "abc", "title": "Demo", "duration": 60.0},
    )

    def download_audio(_url, destination, **_kwargs):
        destination.write_bytes(b"mp3")
        return destination

    monkeypatch.setattr(pipeline.downloader, "download_audio", download_audio)
    monkeypatch.setattr(
        pipeline.downloader,
        "download",
        lambda *_args, **_kwargs: pytest.fail("video download should not run"),
    )
    monkeypatch.setattr(
        pipeline.transcriber,
        "transcribe",
        lambda *_args, **_kwargs: pytest.fail("transcription should not run"),
    )

    result = pipeline.process("https://youtu.be/abc")

    assert result.audio.is_file()
    assert result.video is None
    assert result.transcript is None
