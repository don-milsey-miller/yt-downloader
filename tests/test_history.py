import json
from dataclasses import asdict, replace

import pytest

from youtube_downloader.history import Entry, History
from youtube_downloader.pipeline import JobResult
from youtube_downloader.state import JobPaths


@pytest.fixture(autouse=True)
def isolated_history(monkeypatch, tmp_path):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))


def test_history_uses_original_title_and_falls_back_if_metadata_is_unreadable(tmp_path):
    url = "https://youtu.be/first"
    title = "Café — 東京"
    paths = JobPaths.create(tmp_path, title, url)
    paths.directory.mkdir()
    result = JobResult(url, paths.directory, None, paths.audio, None, ())
    assert Entry.from_result(result).title == paths.directory.name
    paths.metadata.write_text("broken", encoding="utf-8")
    assert Entry.from_result(result).title == paths.directory.name

    paths.metadata.write_text(
        json.dumps({"source": {"title": title}}, ensure_ascii=False), encoding="utf-8"
    )
    audio = Entry.from_result(result)
    assert audio.title == title and audio.kind == "MP3"
    full = Entry.from_result(replace(result, video=paths.video, transcript=paths.transcript))
    assert full.kind == "MP4 + MP3 + TXT"
    assert full.folder == str(paths.directory)


def test_history_recovers_from_invalid_data_and_skips_malformed_rows(tmp_path):
    path = History().path
    path.parent.mkdir()
    path.write_text("not JSON", encoding="utf-8")
    assert History().items == []
    valid = Entry("Title", str(tmp_path), "MP3", "Today")
    rows = [None, {"title": "Incomplete"}, dict(asdict(valid), folder=0), asdict(valid)]
    path.write_text(json.dumps(rows), encoding="utf-8")
    assert History().items == [valid]


def test_history_keeps_newest_200_and_replaces_existing_folder(tmp_path):
    entries = [Entry(str(i), str(tmp_path / str(i)), "MP3", "Today") for i in range(200)]
    path = History().path
    path.parent.mkdir()
    path.write_text(json.dumps([asdict(item) for item in entries]), encoding="utf-8")

    history = History()
    newer = replace(entries[10], title="New title")
    history.record(newer)
    latest = Entry("Latest", str(tmp_path / "new"), "MP3", "Today")
    history.record(latest)
    assert History().items == [latest, newer, *entries[:10], *entries[11:-1]]


def test_clear_removes_only_the_index_and_never_media(tmp_path):
    folder = tmp_path / "Saved videos"
    folder.mkdir()
    media = folder / "clip_audio.mp3"
    media.write_bytes(b"placeholder")
    history = History()
    history.record(Entry("Clip", str(folder), "MP3", "Today"))
    history.clear()
    assert not history.items and not History().items
    assert media.read_bytes() == b"placeholder"
