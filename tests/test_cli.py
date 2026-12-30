from unittest.mock import Mock

import pytest

from youtube_downloader.cli import build_parser, main
from youtube_downloader.config import default_output_dir
from youtube_downloader.pipeline import JobResult


def test_cli_defaults() -> None:
    args = build_parser().parse_args(["https://youtu.be/abc"])
    assert args.model == "small.en"
    assert args.output_dir == default_output_dir()
    assert args.urls == ["https://youtu.be/abc"]
    assert not args.audio_only
    assert args.request_delay == 0.75
    assert args.min_download_delay == 10.0
    assert args.max_download_delay == 20.0
    assert args.concurrent_fragments == 1


def test_cli_audio_only_mode() -> None:
    args = build_parser().parse_args(["--audio-only", "https://youtu.be/abc"])
    assert args.audio_only


@pytest.mark.parametrize(
    ("args", "expect_transcript"),
    [
        ([], True),
        (["--audio-only"], False),
        (["--audio-only", "--transcript"], True),
        (["--no-transcript"], False),
    ],
)
def test_transcript_flags_and_legacy_defaults(monkeypatch, tmp_path, args, expect_transcript):
    monkeypatch.setattr("youtube_downloader.cli.configure_logging", lambda: tmp_path / "cli.log")
    pipeline = Mock()
    monkeypatch.setattr("youtube_downloader.cli.Pipeline", pipeline)
    pipeline.return_value.process.return_value = JobResult(
        "https://youtu.be/abc", tmp_path, None, tmp_path / "clip_audio.mp3", None, ()
    )
    assert main([*args, "https://youtu.be/abc"]) == 0
    assert pipeline.call_args.args[0].include_transcript is expect_transcript


def test_cli_reports_saved_media_on_failed_transcription(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr("youtube_downloader.cli.configure_logging", lambda: tmp_path / "cli.log")
    pipeline = Mock()
    monkeypatch.setattr("youtube_downloader.cli.Pipeline", pipeline)
    url = "https://youtu.be/abc"
    pipeline.return_value.process.return_value = JobResult(
        url, tmp_path, None, tmp_path / "clip_audio.mp3", None, (), "No speech"
    )
    assert main(["--audio-only", "--transcript", url]) == 1
    errors = capsys.readouterr().err
    assert "No speech" in errors and str(tmp_path) in errors


def test_cli_reports_shared_setup_failure_once(monkeypatch, tmp_path, capsys) -> None:
    monkeypatch.setattr("youtube_downloader.cli.configure_logging", lambda: tmp_path / "cli.log")
    monkeypatch.setattr("shutil.which", lambda _name: None)
    assert main(["https://youtu.be/first", "https://youtu.be/second"]) == 1
    captured = capsys.readouterr()
    assert captured.err.count("Missing required executable") == 1
    assert "Completed" not in captured.out
