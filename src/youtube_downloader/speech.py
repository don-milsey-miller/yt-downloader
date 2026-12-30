"""Prepare optional transcription tools outside the app's own environment."""

from __future__ import annotations

import importlib
import logging
import os
import subprocess
import sys
import tempfile
from collections.abc import Callable
from pathlib import Path
from threading import Event

from .config import default_config_dir
from .errors import DependencyError, ProcessingCancelled

logger = logging.getLogger(__name__)
Progress = Callable[[str, float | None], None]
REQUIREMENTS = ("faster-whisper>=1.1.0,<2", "av>=18.1.1,<19")
_MARKER = ".yt-downloader-speech"

# Check the native libraries in a child process before exposing them to the GUI.
# A one-tenth-second silent WAV also exercises the Whisper/PyAV API boundary.
_PROBE = """
import io, sys, wave
sys.path.append(sys.argv[1])
from faster_whisper import WhisperModel, decode_audio
import onnxruntime
sample = io.BytesIO()
with wave.open(sample, "wb") as audio:
    audio.setparams((1, 2, 16000, 0, "NONE", ""))
    audio.writeframes(bytes(3200))
sample.seek(0)
if len(decode_audio(sample)) != 1600:
    raise RuntimeError("Transcript decoder check failed")
"""


def speech_dir() -> Path:
    # Native wheels cannot be shared across Python minor versions.
    return default_config_dir() / f"speech-v1-py{sys.version_info.major}{sys.version_info.minor}"


def check_cancelled(cancel_event: Event | None) -> None:
    if cancel_event and cancel_event.is_set():
        raise ProcessingCancelled("Processing cancelled.")


def _run(args: list[str], cancel_event: Event | None, temp: Path | None = None) -> bool:
    check_cancelled(cancel_event)
    python = Path(sys.executable)
    if python.name.lower() == "pythonw.exe":
        python = python.with_name("python.exe")
    # Keep pip's scratch space in staging so cancellation cleans it up as well.
    env = os.environ.copy()
    if temp:
        env.update(TMP=str(temp), TEMP=str(temp), TMPDIR=str(temp))
    with subprocess.Popen(
        [str(python), "-I", *args],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        env=env,
    ) as child:
        try:
            while child.poll() is None:
                check_cancelled(cancel_event)
                try:
                    child.wait(0.25)
                except subprocess.TimeoutExpired:
                    continue
        finally:
            if child.poll() is None:
                child.kill()
    check_cancelled(cancel_event)
    if child.returncode:
        logger.warning("event=speech_setup_failed exit_code=%s", child.returncode)
    return child.returncode == 0


def _prepare(target: Path, cancel_event: Event | None, progress: Progress | None) -> None:
    from PySide6.QtCore import QLockFile

    target.parent.mkdir(parents=True, exist_ok=True)
    lock = QLockFile(str(target.with_suffix(".lock")))
    lock.setStaleLockTime(0)
    if not lock.tryLock(0):
        raise DependencyError("Transcript setup is busy. Wait a minute and try again.")
    try:
        if target.exists():
            if not (target / _MARKER).is_file():
                raise DependencyError(
                    f"Transcript setup found an unrelated folder at {target}. "
                    "Move it to a safe location and try again."
                )
            if _run(["-c", _PROBE, str(target)], cancel_event):
                return
        if progress:
            progress("Setting up transcripts. This can take a few minutes.", None)
        with tempfile.TemporaryDirectory(dir=target.parent, prefix="speech-") as staging:
            packages = Path(staging) / "packages"
            args = [
                "-m",
                "pip",
                "--isolated",
                "--disable-pip-version-check",
                "--no-input",
                "install",
                "--only-binary=:all:",
                "--no-compile",
                "--target",
                str(packages),
                *REQUIREMENTS,
            ]
            if not _run(args, cancel_event, Path(staging)):
                raise DependencyError(
                    "Could not download transcript tools. Check your internet connection "
                    "and free disk space, then try again."
                )
            if progress:
                progress("Checking transcript tools", None)
            if not _run(["-c", _PROBE, str(packages)], cancel_event):
                raise DependencyError("Transcript tools could not start. Please run setup again.")
            check_cancelled(cancel_event)
            (packages / _MARKER).touch()
            # Never expose a partially installed package tree or overwrite a working one.
            if target.exists():
                if not (target / _MARKER).is_file():
                    raise DependencyError("The transcript folder changed. Please try again.")
                target.rename(Path(staging) / "broken")
            packages.rename(target)
    finally:
        lock.unlock()


def ensure_speech(cancel_event: Event | None = None, progress: Progress | None = None):
    """Return WhisperModel, downloading its libraries on first use only."""
    check_cancelled(cancel_event)
    try:
        # The development extra and an already activated cache take this fast path.
        from faster_whisper import WhisperModel

        return WhisperModel
    except ModuleNotFoundError as exc:
        if exc.name != "faster_whisper":
            raise DependencyError(
                "Transcript tools are incomplete. Please run setup again."
            ) from exc

    target = speech_dir()
    try:
        _prepare(target, cancel_event, progress)
        if str(target) not in sys.path:
            sys.path.append(str(target))
        importlib.invalidate_caches()
        from faster_whisper import WhisperModel

        return WhisperModel
    except (OSError, ImportError) as exc:
        raise DependencyError(
            "Could not open the transcript tools. Check free disk space and restart the app."
        ) from exc


def prepare_model(name: str, cancel_event: Event | None, progress: Progress | None) -> None:
    """Reuse the existing model cache, or fetch missing files in a cancellable child."""
    from faster_whisper import download_model

    check_cancelled(cancel_event)
    try:
        cached = Path(download_model(name, local_files_only=True))
    except FileNotFoundError:
        pass
    else:
        if all(
            (cached / file).is_file() for file in ("config.json", "model.bin", "tokenizer.json")
        ):
            return
    if progress:
        progress("Downloading the English speech model. This can take a few minutes.", None)
    fetch = (
        "import sys; sys.path.append(sys.argv[1]); "
        "from faster_whisper import download_model; download_model(sys.argv[2])"
    )
    if not _run(["-c", fetch, str(speech_dir()), name], cancel_event):
        raise DependencyError(
            "Could not download the English speech model. Check your internet connection "
            "and free disk space, then try again."
        )
