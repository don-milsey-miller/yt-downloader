"""Smoke-test a disposable, freshly installed copy of the Windows bundle."""

import importlib.util
import os
import shutil
import sys
import time
from pathlib import Path

from PySide6.QtWidgets import QApplication

from youtube_downloader import __version__
from youtube_downloader.config import Settings, save_settings
from youtube_downloader.gui import Application
from youtube_downloader.speech import ensure_speech

slot = Path(sys.prefix)
root = Path(os.environ["LOCALAPPDATA"])
assert slot.parent == root / "YT Downloader" and (slot / ".prebuilt").is_file()
assert __version__ == os.environ["YT_TEST_VERSION"]
for name in ("faster_whisper", "av", "ctranslate2", "onnxruntime"):
    assert importlib.util.find_spec(name) is None
for name in ("node", "ffmpeg", "ffprobe"):
    assert Path(shutil.which(name)).is_relative_to(root)

# Simulate an accidentally removed helper in this test installation.
(slot / "node" / "node.exe").unlink()
app = QApplication([])
window = Application()
window.show()
deadline = time.monotonic() + 240
while window.checking and time.monotonic() < deadline:
    app.processEvents()
    time.sleep(0.05)
assert not window.checking and "Tools ready" in window.health.text(), window.diag.health.text()
assert window.home.audio.isChecked()
assert Path(shutil.which("node")).is_relative_to(root)
window.close()
save_settings(Settings())
print("Core GUI, private tools and automatic repair verified.")
assert ensure_speech(progress=lambda message, _: print(message))
print("Verified optional speech libraries without downloading a model.")
