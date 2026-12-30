import shutil
import subprocess
from pathlib import Path

import pytest
from faster_whisper.audio import decode_audio

from youtube_downloader.media import create_mp3, ensure_mp4, media_duration


@pytest.mark.skipif(
    shutil.which("ffmpeg") is None or shutil.which("ffprobe") is None,
    reason="FFmpeg executables are not installed",
)
def test_ffmpeg_remux_and_audio_extraction(tmp_path: Path) -> None:
    source = tmp_path / "synthetic_source.mkv"
    video = tmp_path / "synthetic_video.mp4"
    audio = tmp_path / "synthetic_audio.mp3"
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-loglevel",
            "error",
            "-f",
            "lavfi",
            "-i",
            "testsrc2=size=320x180:rate=24",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=440:sample_rate=44100",
            "-t",
            "1",
            "-c:v",
            "mpeg4",
            "-c:a",
            "aac",
            str(source),
        ],
        check=True,
        capture_output=True,
    )

    ensure_mp4(source, video)
    create_mp3(video, audio, quality=2)

    assert not source.exists()
    assert media_duration(video) == pytest.approx(1.0, abs=0.15)
    assert media_duration(audio) == pytest.approx(1.0, abs=0.15)
    # Exercise the actual speech decoder without a model download.
    assert len(decode_audio(str(audio))) == pytest.approx(16000, rel=0.15)
