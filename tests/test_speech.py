"""Exercise first-use setup without network access or real speech libraries."""

import subprocess
import sys
from pathlib import Path
from threading import Event
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from youtube_downloader import speech
from youtube_downloader.errors import DependencyError, ProcessingCancelled


@pytest.fixture
def cache(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    monkeypatch.setattr(sys, "path", sys.path.copy())
    monkeypatch.setitem(sys.modules, "faster_whisper", None)
    return speech.speech_dir()


def test_preinstalled_speech_skips_setup(cache, monkeypatch):
    monkeypatch.setitem(sys.modules, "faster_whisper", SimpleNamespace(WhisperModel=object))
    monkeypatch.setattr(speech, "_run", Mock(side_effect=AssertionError("Unexpected setup")))
    assert speech.ensure_speech() is object
    assert not cache.exists()


def test_first_use_stages_checks_activates_and_reuses(cache, monkeypatch):
    calls = []
    progress = Mock()

    def run(args, cancel_event, temp=None):
        calls.append(args[0])
        if args[0] == "-m":
            assert args[1] == "pip" and "--only-binary=:all:" in args
            assert all(package in args for package in speech.REQUIREMENTS)
            packages = Path(args[args.index("--target") + 1])
            assert packages.parent == temp and packages != cache
            packages.mkdir()
            (packages / "wheel").touch()
            assert not cache.exists()
        else:
            assert (Path(args[-1]) / "wheel").is_file()
            monkeypatch.setitem(sys.modules, "faster_whisper", SimpleNamespace(WhisperModel=object))
        return True

    monkeypatch.setattr(speech, "_run", run)
    assert speech.ensure_speech(progress=progress) is object
    assert progress.call_count == 2
    assert str(cache) in sys.path and (cache / "wheel").exists()
    assert calls == ["-m", "-c"]
    monkeypatch.setitem(sys.modules, "faster_whisper", None)
    assert speech.ensure_speech() is object
    assert calls == ["-m", "-c", "-c"]


@pytest.mark.parametrize("failure", ["pip", "probe", "cancel"])
def test_failed_or_cancelled_setup_never_publishes_partial_install(cache, monkeypatch, failure):
    cancel = Event()

    def run(args, cancel_event, temp=None):
        if args[0] == "-m":
            (temp / "packages").mkdir()
            return failure != "pip"
        if failure == "cancel":
            cancel_event.set()
        return failure != "probe"

    monkeypatch.setattr(speech, "_run", run)
    with pytest.raises(ProcessingCancelled if failure == "cancel" else DependencyError):
        speech.ensure_speech(cancel)
    assert not list(cache.parent.iterdir())
    assert str(cache) not in sys.path


def test_repair_protects_user_files_and_only_replaces_broken_cache_after_success(
    cache, monkeypatch
):
    cache.mkdir(parents=True)
    old = cache / "old"
    old.touch()
    run = Mock(return_value=False)
    monkeypatch.setattr(speech, "_run", run)
    with pytest.raises(DependencyError, match="unrelated"):
        speech.ensure_speech()
    run.assert_not_called()
    assert old.exists()
    (cache / speech._MARKER).touch()
    with pytest.raises(DependencyError, match="internet"):
        speech.ensure_speech()
    assert old.exists()

    def repair(args, cancel_event, temp=None):
        assert old.exists()
        if temp:
            (temp / "packages").mkdir()
        return args[-1] != str(cache)

    monkeypatch.setattr(speech, "_run", repair)
    speech._prepare(cache, None, None)
    assert cache.exists() and not old.exists()


def test_cancel_stops_the_setup_process(monkeypatch):
    cancel = Event()
    child = Mock(returncode=None)
    child.poll.return_value = None

    def wait(timeout):
        cancel.set()
        raise subprocess.TimeoutExpired("pip", timeout)

    child.wait.side_effect = wait
    process = Mock()
    process.return_value.__enter__ = Mock(return_value=child)
    process.return_value.__exit__ = Mock(return_value=False)
    monkeypatch.setattr(speech.subprocess, "Popen", process)
    with pytest.raises(ProcessingCancelled):
        speech._run(["-m", "pip"], cancel)
    child.kill.assert_called_once()
    assert process.call_args.args[0][1:] == ["-I", "-m", "pip"]


def test_model_setup_reuses_complete_model_and_fetches_incomplete_one(cache, monkeypatch):
    cache.mkdir(parents=True)
    lookup = Mock(return_value=str(cache))
    monkeypatch.setitem(sys.modules, "faster_whisper", SimpleNamespace(download_model=lookup))
    run = Mock(return_value=True)
    monkeypatch.setattr(speech, "_run", run)
    for file in ("model.bin", "config.json", "tokenizer.json"):
        (cache / file).touch()
    speech.prepare_model("small.en", None, None)
    lookup.assert_called_once_with("small.en", local_files_only=True)
    run.assert_not_called()
    (cache / "model.bin").unlink()
    speech.prepare_model("small.en", None, None)
    assert run.call_args.args[0][-1] == "small.en"
    lookup.side_effect = FileNotFoundError()
    run.return_value = False
    with pytest.raises(DependencyError, match="English speech model"):
        speech.prepare_model("medium.en", None, None)
