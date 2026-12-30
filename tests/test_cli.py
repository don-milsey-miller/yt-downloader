from youtube_downloader.cli import build_parser, main
from youtube_downloader.config import default_output_dir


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


def test_cli_reports_shared_setup_failure_once(monkeypatch, tmp_path, capsys) -> None:
    monkeypatch.setattr("youtube_downloader.cli.configure_logging", lambda: tmp_path / "cli.log")
    monkeypatch.setattr("shutil.which", lambda _name: None)
    assert main(["https://youtu.be/first", "https://youtu.be/second"]) == 1
    captured = capsys.readouterr()
    assert captured.err.count("Missing required executable") == 1
    assert "Completed" not in captured.out
