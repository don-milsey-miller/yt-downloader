from youtube_downloader.naming import directory_name, snake_case, url_fingerprint


def test_snake_case_retains_unicode_letters() -> None:
    assert snake_case("  Café déjà vu — 東京!  ") == "café_déjà_vu_東京"


def test_snake_case_avoids_windows_reserved_names() -> None:
    assert snake_case("CON") == "con_video"


def test_snake_case_collapses_separators_and_limits_length() -> None:
    assert snake_case("One---Two___Three") == "one_two_three"
    assert len(snake_case("a" * 500)) == 80


def test_directory_name_has_stable_lowercase_fingerprint() -> None:
    url = "https://www.youtube.com/watch?v=abc123"
    assert directory_name("My Video", url) == f"my_video_{url_fingerprint(url)}"
    assert len(url_fingerprint(url)) == 8
