from pathlib import Path

import pytest

from youtube_downloader.errors import InvalidUrlError
from youtube_downloader.urls import (
    collect_urls,
    read_url_file,
    validate_youtube_profile_url,
    validate_youtube_url,
)


@pytest.mark.parametrize(
    "url",
    [
        "https://www.youtube.com/watch?v=abc123",
        "https://youtu.be/abc123",
        "https://music.youtube.com/watch?v=abc123",
    ],
)
def test_validate_youtube_url_accepts_supported_hosts(url: str) -> None:
    assert validate_youtube_url(url) == url


@pytest.mark.parametrize(
    "url",
    [
        "",
        "not-a-url",
        "https://example.com/watch?v=abc123",
        "file:///c:/video.mp4",
        "https://www.youtube.com/",
    ],
)
def test_validate_youtube_url_rejects_invalid_input(url: str) -> None:
    with pytest.raises(InvalidUrlError):
        validate_youtube_url(url)


@pytest.mark.parametrize(
    "url",
    [
        "https://www.youtube.com/@creator",
        "https://youtube.com/@creator/videos",
        "https://www.youtube.com/channel/UC123",
        "https://www.youtube.com/c/Creator",
        "https://www.youtube.com/user/Creator",
    ],
)
def test_validate_youtube_profile_url_accepts_channel_forms(url: str) -> None:
    assert validate_youtube_profile_url(url) == url


@pytest.mark.parametrize(
    "url",
    [
        "",
        "https://youtu.be/abc123",
        "https://www.youtube.com/watch?v=abc123",
        "https://example.com/@creator",
    ],
)
def test_validate_youtube_profile_url_rejects_non_profiles(url: str) -> None:
    with pytest.raises(InvalidUrlError):
        validate_youtube_profile_url(url)


def test_read_and_collect_url_file(tmp_path: Path) -> None:
    path = tmp_path / "urls.txt"
    path.write_text(
        "\ufeff# videos\nhttps://youtu.be/one\n\nhttps://youtu.be/two\n",
        encoding="utf-8",
    )
    assert read_url_file(path) == ["https://youtu.be/one", "https://youtu.be/two"]
    assert collect_urls(["https://youtu.be/one"], path) == [
        "https://youtu.be/one",
        "https://youtu.be/two",
    ]
