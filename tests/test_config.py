import json
from pathlib import Path

import pytest

from youtube_downloader.config import Settings, load_settings, save_settings


def test_settings_round_trip_rate_controls(tmp_path: Path) -> None:
    path = tmp_path / "settings.json"
    expected = Settings(
        output_dir=tmp_path / "downloads",
        audio_only=True,
        include_transcript=True,
        request_delay_seconds=1.25,
        min_download_delay_seconds=12,
        max_download_delay_seconds=24,
        concurrent_fragments=2,
        user_agent=" Browser UA ",
    )

    save_settings(expected, path)
    loaded = load_settings(path)

    assert loaded.output_dir == (tmp_path / "downloads").resolve()
    assert loaded.audio_only is True
    assert loaded.include_transcript is True
    assert loaded.request_delay_seconds == 1.25
    assert loaded.min_download_delay_seconds == 12
    assert loaded.max_download_delay_seconds == 24
    assert loaded.concurrent_fragments == 2
    assert loaded.user_agent == "Browser UA"


def test_settings_reject_invalid_rate_controls() -> None:
    with pytest.raises(ValueError, match="maximum download delay"):
        Settings(
            min_download_delay_seconds=20,
            max_download_delay_seconds=10,
        ).normalized()

    with pytest.raises(ValueError, match="between 1 and 8"):
        Settings(concurrent_fragments=0).normalized()

    with pytest.raises(ValueError, match="single line"):
        Settings(user_agent="Mozilla/5.0\r\nInjected: value").normalized()


def test_invalid_saved_settings_fall_back_to_defaults(tmp_path: Path) -> None:
    path = tmp_path / "settings.json"
    path.write_text("{not json", encoding="utf-8")

    assert load_settings(path) == Settings()


@pytest.mark.parametrize("audio_only", [True, False])
def test_upgrade_keeps_previous_format_and_transcript_choice(tmp_path, audio_only):
    path = tmp_path / "settings.json"
    path.write_text(json.dumps({"schema_version": 1, "audio_only": audio_only}))
    old = load_settings(path)
    assert old.audio_only is audio_only
    assert old.include_transcript is (not audio_only)
    save_settings(old, path)
    assert load_settings(path) == old
