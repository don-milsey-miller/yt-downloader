from pathlib import Path
from unittest.mock import Mock

import pytest

from youtube_downloader.config import Settings
from youtube_downloader.errors import AppError, ProcessingCancelled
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


@pytest.fixture
def completed_media(monkeypatch, tmp_path):
    """Exercise the real transcript decision and cache with synthetic completed media."""
    monkeypatch.setattr(Pipeline, "preflight", lambda self: None)
    monkeypatch.setattr("youtube_downloader.pipeline.media_duration", lambda _path: 60.0)
    monkeypatch.setattr("youtube_downloader.pipeline.valid_audio", lambda *a, **kw: True)
    monkeypatch.setattr("youtube_downloader.pipeline.valid_video", lambda _path: True)
    monkeypatch.setattr(
        "youtube_downloader.downloader.Downloader.fetch_metadata",
        lambda self, url: {"id": "abc", "title": "Demo", "duration": 60.0},
    )
    return tmp_path


@pytest.mark.parametrize("audio_only", [True, False])
@pytest.mark.parametrize("include_transcript", [True, False])
def test_transcript_is_independent_of_format(
    completed_media, monkeypatch, audio_only, include_transcript
):
    pipeline = Pipeline(
        Settings(
            output_dir=completed_media, audio_only=audio_only, include_transcript=include_transcript
        )
    )
    url = "https://youtu.be/abc"

    def save_text(audio, text, **kwargs):
        text.write_text("Example")

    transcribe = Mock(side_effect=save_text)
    monkeypatch.setattr(pipeline.transcriber, "transcribe", transcribe)
    result = pipeline.process(url)
    assert (result.video is None) is audio_only
    assert (result.transcript is not None) is include_transcript
    assert ("video" in result.skipped_stages) == (not audio_only)
    assert "audio" in result.skipped_stages
    retry = pipeline.process(url)
    assert ("transcript" in retry.skipped_stages) is include_transcript
    assert transcribe.call_count == int(include_transcript)


def test_failed_speech_can_retry_without_redownloading_media(completed_media, monkeypatch):
    pipeline = Pipeline(Settings(output_dir=completed_media, include_transcript=True))
    speech = Mock(side_effect=[AppError("Offline"), ProcessingCancelled()])
    monkeypatch.setattr(pipeline.transcriber, "transcribe", speech)
    url = "https://youtu.be/abc"
    partial = pipeline.process(url)
    assert partial.transcript is None and "Offline" in partial.transcript_error
    assert partial.skipped_stages == ("audio",)
    with pytest.raises(ProcessingCancelled):
        pipeline.process(url)
