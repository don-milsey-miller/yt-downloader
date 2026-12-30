from pathlib import Path
from threading import Event, Thread
from unittest.mock import Mock, call

import pytest

from youtube_downloader.config import Settings
from youtube_downloader.downloader import Downloader
from youtube_downloader.errors import AppError, ProcessingCancelled
from youtube_downloader.pipeline import JobResult, Pipeline
from youtube_downloader.queue_runner import QueueRunner
from youtube_downloader.state import QueueCheckpoint

FIRST = "https://youtu.be/first"
SECOND = "https://youtu.be/second"


@pytest.fixture
def checkpoint(tmp_path: Path) -> QueueCheckpoint:
    return QueueCheckpoint(tmp_path / "queue.json")


@pytest.mark.parametrize("missing", ["ffmpeg", "ffprobe", "node"])
@pytest.mark.parametrize("resume", [False, True])
def test_missing_tool_preserves_saved_queue(monkeypatch, tmp_path, checkpoint, missing, resume):
    checkpoint.start([FIRST, SECOND])
    checkpoint.advance()
    checkpoint.mark_paused()
    original = checkpoint.path.read_bytes()
    monkeypatch.setattr("shutil.which", lambda name: None if name == missing else name)
    monkeypatch.setattr(Pipeline, "process", lambda *_: pytest.fail("unexpected job"))
    emit = Mock()

    runner = QueueRunner(Settings(output_dir=tmp_path), checkpoint, emit)
    runner.run([SECOND] if resume else [FIRST], resume=resume)

    emit.assert_called_once()
    kind, detail = emit.call_args.args
    assert kind == "error"
    assert missing in detail.lower()
    assert checkpoint.path.read_bytes() == original


@pytest.fixture
def media_tools(monkeypatch):
    tools = Mock()
    monkeypatch.setattr("youtube_downloader.pipeline.require_media_tools", tools)
    monkeypatch.setattr("youtube_downloader.downloader.detect_javascript_runtime", lambda: {})
    return tools


def test_unwritable_output_does_not_start_queue(media_tools, tmp_path, checkpoint):
    occupied = tmp_path / "existing_file"
    occupied.touch()
    emit = Mock()
    QueueRunner(Settings(output_dir=occupied), checkpoint, emit).run([FIRST])

    emit.assert_called_once()
    kind, detail = emit.call_args.args
    assert kind == "error"
    assert "not writable" in detail
    assert not checkpoint.path.exists()


def test_failure_then_success_checks_tools_once(monkeypatch, tmp_path, checkpoint, media_tools):
    settings = Settings(output_dir=tmp_path, audio_only=True)
    metadata = Mock(side_effect=[AppError("Unavailable"), {"title": "Demo"}])
    monkeypatch.setattr(Downloader, "fetch_metadata", metadata)
    monkeypatch.setattr("youtube_downloader.pipeline.valid_audio", lambda *a, **kw: True)
    emit = Mock()
    QueueRunner(settings, checkpoint, emit).run([FIRST, SECOND])

    media_tools.assert_called_once()
    assert emit.call_args_list[:4] == [
        call("ready", None),
        call("job_start", FIRST),
        call("progress", (FIRST, "Reading video metadata", None)),
        call("job_error", (FIRST, "Unavailable")),
    ]
    assert emit.call_args_list[4] == call("job_start", SECOND)
    kind, result = emit.call_args_list[-2].args
    assert kind == "job_success"
    assert isinstance(result, JobResult)
    assert result.url == SECOND
    assert emit.call_args_list[-1] == call("complete", None)
    assert not checkpoint.path.exists()


def test_pause_resumes_only_remaining_jobs(monkeypatch, tmp_path, checkpoint, media_tools):
    settings = Settings(output_dir=tmp_path)
    emit = Mock()
    runner = QueueRunner(settings, checkpoint, emit)

    def process(self, url):
        if url == FIRST:
            runner.request_pause()
        return JobResult(url, tmp_path, None, tmp_path / "audio.mp3", None, ())

    monkeypatch.setattr(Pipeline, "process", process)
    runner.run([FIRST, SECOND])
    assert emit.call_args_list[-1] == call("paused", None)
    assert checkpoint.load()["status"] == "paused"
    restored = QueueCheckpoint(checkpoint.path)
    assert restored.pending_urls() == [SECOND]

    emit.reset_mock()
    QueueRunner(settings, restored, emit).run(restored.pending_urls(), resume=True)
    assert emit.call_args_list[0:2] == [call("ready", None), call("job_start", SECOND)]
    assert emit.call_args_list[-1] == call("complete", None)
    assert not checkpoint.path.exists()


def test_cancel_in_flight_stops_worker_and_clears_active_queue(
    monkeypatch, tmp_path, checkpoint, media_tools
):
    started = Event()

    def process(self, url):
        started.set()
        assert self.cancel_event.wait(5)
        raise ProcessingCancelled()

    monkeypatch.setattr(Pipeline, "process", process)
    emit = Mock()
    runner = QueueRunner(Settings(output_dir=tmp_path), checkpoint, emit)
    worker = Thread(target=runner.run, args=([FIRST, SECOND],))
    worker.start()
    assert started.wait(5)
    runner.cancel()
    worker.join(5)

    assert not worker.is_alive()
    assert emit.call_args_list == [
        call("ready", None),
        call("job_start", FIRST),
        call("cancelled", None),
    ]
    assert not checkpoint.path.exists()


def test_cancel_during_preflight_preserves_earlier_queue(tmp_path, checkpoint, media_tools):
    checkpoint.start([FIRST])
    emit = Mock()
    runner = QueueRunner(Settings(output_dir=tmp_path), checkpoint, emit)
    media_tools.side_effect = runner.cancel
    runner.run([SECOND])
    emit.assert_called_once_with("cancelled", None)
    assert checkpoint.pending_urls() == [FIRST]


def test_unexpected_failure_keeps_current_job(monkeypatch, tmp_path, checkpoint, media_tools):
    monkeypatch.setattr(Pipeline, "process", Mock(side_effect=OSError("Disk full")))
    emit = Mock()
    QueueRunner(Settings(output_dir=tmp_path), checkpoint, emit).run([FIRST, SECOND])

    assert emit.call_args_list == [
        call("ready", None),
        call("job_start", FIRST),
        call("error", "Disk full"),
    ]
    assert checkpoint.pending_urls() == [FIRST, SECOND]
