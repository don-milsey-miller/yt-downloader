from youtube_downloader.cli import build_parser
from youtube_downloader.config import default_output_dir


def test_cli_defaults() -> None:
    args = build_parser().parse_args(["https://youtu.be/abc"])
    assert args.model == "small.en"
    assert args.output_dir == default_output_dir()
    assert args.urls == ["https://youtu.be/abc"]
