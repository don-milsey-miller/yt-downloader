from youtube_downloader.cli import build_parser


def test_cli_defaults() -> None:
    args = build_parser().parse_args(["https://youtu.be/abc"])
    assert args.model == "small.en"
    assert str(args.output_dir) == "downloads"
    assert args.urls == ["https://youtu.be/abc"]
