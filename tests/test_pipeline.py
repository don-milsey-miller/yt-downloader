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
