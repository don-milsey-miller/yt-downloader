from pathlib import Path

from youtube_downloader.state import (
    JobPaths,
    JobState,
    initial_state,
    valid_audio,
)


def test_job_paths_are_snake_case_and_separate(tmp_path: Path) -> None:
    paths = JobPaths.create(tmp_path, "Café Interview!", "https://youtu.be/abc")
    assert paths.directory.parent == tmp_path
    assert paths.video.name == "café_interview_video.mp4"
    assert paths.audio.name == "café_interview_audio.mp3"
    assert paths.transcript.name == "café_interview_transcript.txt"


def test_job_state_round_trip(tmp_path: Path) -> None:
    paths = JobPaths.create(tmp_path, "Demo", "https://youtu.be/abc")
    data = initial_state("https://youtu.be/abc", {"id": "abc", "title": "Demo"}, paths)
    state = JobState(paths.metadata, data)
    state.mark_complete("video", duration_seconds=10.0)

    loaded = JobState(paths.metadata, data)
    assert loaded.stage_complete("video")
    assert loaded.data["source"]["video_id"] == "abc"


def test_audio_duration_validation(monkeypatch, tmp_path: Path) -> None:
    video = tmp_path / "video.mp4"
    audio = tmp_path / "audio.mp3"
    video.touch()
    audio.touch()
    durations = {video: 100.0, audio: 100.5}
    monkeypatch.setattr("youtube_downloader.state.media_duration", durations.get)
    assert valid_audio(audio, video)
