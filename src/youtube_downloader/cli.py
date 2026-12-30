"""Command-line interface."""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

from . import __version__
from .config import Settings, default_output_dir
from .errors import AppError, ProcessingCancelled
from .logging_config import configure_logging, sanitize_url
from .pipeline import Pipeline
from .urls import collect_urls


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="yt-downloader",
        description="Download YouTube videos as MP4, extract MP3 audio, and transcribe English.",
    )
    parser.add_argument("urls", nargs="*", help="One or more YouTube video URLs")
    parser.add_argument("--url-file", type=Path, help="UTF-8 text file containing one URL per line")
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=default_output_dir(),
        help="Output directory (default: %%USERPROFILE%%\\Videos\\yt_downloader)",
    )
    parser.add_argument(
        "--model",
        choices=("small.en", "medium.en"),
        default="small.en",
        help="English faster-whisper model (default: small.en)",
    )
    parser.add_argument("--gui", action="store_true", help="Open the desktop interface")
    parser.add_argument(
        "--audio-only",
        action="store_true",
        help="Save MP3 without video. Add --transcript to also save the spoken words.",
    )
    parser.add_argument(
        "--transcript",
        action=argparse.BooleanOptionalAction,
        help="Save an English transcript (default: on for video, off for --audio-only)",
    )
    parser.add_argument(
        "--request-delay",
        type=float,
        default=0.75,
        metavar="SECONDS",
        help="Delay between extraction requests (default: 0.75)",
    )
    parser.add_argument(
        "--min-download-delay",
        type=float,
        default=10.0,
        metavar="SECONDS",
        help="Minimum randomized delay before each download (default: 10)",
    )
    parser.add_argument(
        "--max-download-delay",
        type=float,
        default=20.0,
        metavar="SECONDS",
        help="Maximum randomized delay before each download (default: 20)",
    )
    parser.add_argument(
        "--concurrent-fragments",
        type=int,
        choices=range(1, 9),
        default=1,
        metavar="1-8",
        help="Concurrent media fragments (default: 1)",
    )
    parser.add_argument(
        "--user-agent",
        default="",
        help="Optional browser User-Agent string used for YouTube requests",
    )
    parser.add_argument("--version", action="version", version=__version__)
    return parser


def _progress(url: str, message: str, ratio: float | None) -> None:
    percent = f" ({ratio * 100:5.1f}%)" if ratio is not None else ""
    print(f"[{url}] {message}{percent}", flush=True)


def main(argv: list[str] | None = None) -> int:
    log_path = configure_logging()
    logger = logging.getLogger(__name__)
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.gui:
        from .gui import main as gui_main

        gui_main()
        return 0

    try:
        urls = collect_urls(args.urls, args.url_file)
        if not urls:
            parser.error("provide at least one URL or --url-file")
        settings = Settings(
            output_dir=args.output_dir,
            model_name=args.model,
            audio_only=args.audio_only,
            include_transcript=(
                args.transcript if args.transcript is not None else not args.audio_only
            ),
            request_delay_seconds=args.request_delay,
            min_download_delay_seconds=args.min_download_delay,
            max_download_delay_seconds=args.max_download_delay,
            concurrent_fragments=args.concurrent_fragments,
            user_agent=args.user_agent,
        )
        pipeline = Pipeline(settings, progress=_progress)
        pipeline.preflight()
        results = []
        failures: list[tuple[str, str]] = []
        for url in urls:
            try:
                result = pipeline.process(url)
                if result.transcript_error:
                    failures.append((url, result.transcript_error))
                    print(f"Saved media in {result.directory}", file=sys.stderr)
                    print(f"Error [{url}]: {result.transcript_error}", file=sys.stderr)
                else:
                    results.append(result)
            except ProcessingCancelled:
                raise
            except AppError as exc:
                failures.append((url, str(exc)))
                logger.exception("event=job_failed url=%s", sanitize_url(url))
                print(f"Error [{url}]: {exc}", file=sys.stderr)
    except ProcessingCancelled:
        logger.info("event=processing_cancelled")
        print("Processing cancelled.", file=sys.stderr)
        return 130
    except (AppError, ValueError) as exc:
        logger.exception("event=application_error")
        print(f"Error: {exc}", file=sys.stderr)
        print(f"Log: {log_path}", file=sys.stderr)
        return 1

    print("\nCompleted:")
    for result in results:
        skipped = f"; skipped: {', '.join(result.skipped_stages)}" if result.skipped_stages else ""
        print(f"  {result.directory}{skipped}")
    if failures:
        print(f"\nFailed: {len(failures)} of {len(urls)} job(s).", file=sys.stderr)
        print(f"Log: {log_path}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
